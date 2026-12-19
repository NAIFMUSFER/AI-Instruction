// The street beside the plot (public/app/render/street-band.mjs), in Node (owner 2026-12-08:
// «إذا أرض العميل على شارع أو شارعين أو أكثر، كيف نضيف الشارع مثل الفيديو؟»):
//  - a street is drawn only on a side the design states: the plot rules' streets when the owner
//    gave them, a site's streets, or the entrance the visitor's own words named; never an
//    assumed one, and old single-width sites keep their one width;
//  - each band is as wide as its street (2 m sidewalk on a 15 cm kerb, a carriageway of at least
//    3 m, a thin far sidewalk), lies outside the plot, runs on past a corner with no street and
//    meets the other street in a junction at a shared corner; lamps every ~25 m;
//  - its surfaces are the realism presets (render/realism.mjs), one instanced draw a surface,
//    a few thousand triangles, every object tagged as presentation;
//  - «مستوى الشارع» stands on the far sidewalk only when the building is still whole from there;
//  - the software view's flat tops and the disclosure line.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as THREE from 'three';
import * as S from '../../public/app/render/street-band.mjs';
import {PBR_PRESETS} from '../../public/app/render/realism.mjs';

let checks = 0;
const ok = (value, message) => { assert.ok(value, message); checks++; };
const eq = (a, b, message) => { assert.deepEqual(a, b, message); checks++; };

// 1. The surfaces are realism's presets; the paint is the landscape's road marking.
for (const [kind, surface] of Object.entries(S.STREET_SURFACES)) {
  if (!surface.preset) continue;
  const preset = PBR_PRESETS[surface.preset];
  ok(preset, kind + ' names a realism preset');
  eq([surface.color, surface.roughness, surface.metalness], [preset.color, preset.roughness, preset.metalness], kind + ' keeps the preset values');
}
const realismSource = fs.readFileSync(new URL('../../public/app/render/realism.mjs', import.meta.url), 'utf8');
ok(/color:paint\?0xf4f3ee:0x999999,roughness:paint\?\.55:/.test(realismSource) && S.STREET_SURFACES.paint.color === '#f4f3ee' && S.STREET_SURFACES.paint.roughness === .55,
  'the centre-line paint is the landscape\'s road marking');

// 2. Which streets are stated.
const rules = (streets, source, widths = {}, sources = {}) => ({streets, street_source: source, street_width_m: widths[streets[0]] ?? null,
  street_width_source: sources[streets[0]] ?? 'assumed', street_widths_m: widths, street_width_sources: sources});
eq(S.statedStreets({rules: rules(['N'], 'assumed')}), [], 'assumed plot-rule streets are never drawn');
eq(S.statedStreets({rules: rules(['N'], 'assumed'), site: {streets: ['N']}, apartment: {street_edge: 'N', understanding: {entrance: {source: 'text'}}}}), [],
  'the plot rules decide: an assumed street stays undrawn whatever else names it');
eq(S.statedStreets({rules: rules(['S', 'E'], 'user', {S: 20, E: 12}, {S: 'user', E: 'user'})}),
  [{side: 'S', width: 20, source: 'user'}, {side: 'E', width: 12, source: 'user'}], 'two stated streets, each its own width, the front first');
eq(S.statedStreets({rules: rules(['W', 'N'], 'user', {W: 15}, {W: 'assumed'})}),
  [{side: 'W', width: 15, source: 'assumed'}, {side: 'N', width: 15, source: 'assumed'}], 'a stated street of unknown width is drawn at the assumed 15 m');
// a plot-rules summary of an old stamp (one width, no per-side fields) reads as before
eq(S.statedStreets({rules: {streets: ['E', 'S'], street_source: 'user', street_width_m: 25, street_width_source: 'user'}}),
  [{side: 'E', width: 25, source: 'user'}, {side: 'S', width: 15, source: 'assumed'}], 'an old stamp: its one width is the front\'s');
eq(S.statedStreets({site: {streets: ['S', 'E'], street_width_m: 20}}), [{side: 'S', width: 20, source: 'user'}, {side: 'E', width: 20, source: 'user'}],
  'an old site: its one street width for every street, as the site sheet reads it');
eq(S.statedStreets({site: {streets: ['S', 'E'], street_width_m: 20, street_widths_m: {E: 12}}}), [{side: 'S', width: 20, source: 'user'}, {side: 'E', width: 12, source: 'user'}],
  'a site with widths per side: street_width_m is the front\'s');
eq(S.statedStreets({site: {streets: [{side: 'n', width_m: 30}, {edge: 'W'}, 'X', 'N']}}), [{side: 'N', width: 30, source: 'user'}, {side: 'W', width: 15, source: 'assumed'}],
  'site street items: a side or an edge, an own width, unknown sides and repeats left out');
eq(S.statedStreets({site: {streets: ['N', 'E', 'S', 'W', 'N']}}).map(s => s.side), ['N', 'E', 'S', 'W'], 'four streets at most');
eq(S.statedStreets({apartment: {street_edge: 'E', understanding: {entrance: {source: 'text'}}}}), [{side: 'E', width: 15, source: 'assumed'}],
  'the visitor\'s apartment: the entrance side his own words named');
eq(S.statedStreets({apartment: {street_edge: 'N', understanding: {entrance: {source: 'assumed'}}}}), [], 'an assumed entrance draws no street');
eq(S.statedStreets({site: {w: 20, d: 25}}), [], 'nothing stated, nothing drawn');

// 3. The layout: plot 20 × 25, streets south (20 m) and east (12 m).
const plot = [0, 0, 20, 25], streets = [{side: 'S', width: 20, source: 'user'}, {side: 'E', width: 12, source: 'user'}];
const L = S.streetBandLayout(plot, streets);
eq(L.streets.map(s => [s.side, s.width, s.carriageway, s.far, s.total]), [['S', 20, 17, 1, 20], ['E', 12, 9, 1, 12]], 'each street as wide as it is');
eq(L.junctions.map(j => j.corner), ['SE'], 'a junction where the two streets meet');
const all = Object.values(L.boxes).flat(), eps = 1e-6;
const inside = ([x0, , z0, x1, , z1]) => x0 < plot[2] - eps && x1 > plot[0] + eps && z0 < plot[3] - eps && z1 > plot[1] + eps;
ok(all.length && !all.some(inside), 'nothing is drawn on the plot');
const north = ([x0, , z0, x1, , z1]) => z1 <= plot[1] + eps && x1 > plot[0] + eps && x0 < plot[2] - eps;
const west = ([x0, , z0, x1, , z1]) => x1 <= plot[0] + eps && z1 > plot[1] + eps && z0 < plot[3] - eps;
ok(!all.some(north) && !all.some(west), 'nothing on the sides with no stated street');
ok(all.some(([x0, , z0]) => x0 >= plot[2] - eps && z0 >= plot[3] - eps), 'the junction fills the corner both streets share');
const south = L.bands.find(b => b.side === 'S'), east = L.bands.find(b => b.side === 'E');
eq(south.rect, [-S.RUN_ON_M, 25, 20, 45], 'the south street runs on past the west corner and stops at the junction');
eq(east.rect, [20, -S.RUN_ON_M, 32, 25], 'the east street runs on past the north corner');
eq(L.boxes.kerb.filter(b => b[4] > 0).length, 4, 'a near and a far kerb a street');
ok(L.boxes.paving.every(b => b[4] === S.KERB_M) && L.boxes.kerb.every(b => b[4] > S.KERB_M), 'sidewalks 15 cm up, kerb stones just proud of them');
ok(L.boxes.asphalt.every(b => b[4] < .05), 'the carriageway lies at street level');
const dash = L.boxes.paint[0];
ok(Math.abs((dash[2] + dash[5]) / 2 - (25 + S.SIDEWALK_M + 17 / 2)) < 1e-9, 'the dashes run down the middle of the carriageway');
ok(L.boxes.paint.every(([x0, , z0, x1, , z1]) => !(x1 > 20 + eps && z1 > 25 + eps && x0 >= 20 - eps && z0 >= 25 - eps)), 'no dashes in the junction');
eq(L.lamps.length, 2, 'lamps about every 25 m (28 m and 33 m runs: one each)');
const long = S.streetBandLayout([0, 0, 80, 30], [{side: 'N', width: 30}]);
eq(long.lamps.length, Math.round(96 / 25), 'a 96 m run: four lamps');
eq(long.junctions, [], 'one street, no junction');
const narrow = S.streetBandLayout(plot, [{side: 'N', width: 4}]).streets[0];
eq([narrow.carriageway, narrow.far, narrow.total], [3, 0, 5], 'a 4 m lane still has a 3 m carriageway and no far sidewalk');
const four = S.streetBandLayout(plot, ['N', 'E', 'S', 'W'].map(side => ({side, width: 15})));
eq(four.junctions.map(j => j.corner), ['NW', 'NE', 'SW', 'SE'], 'a plot on four streets: four junctions');
eq(S.streetBandLayout(plot, []).bands, [], 'no street, no band');
eq(S.streetBandLayout([0, 0, 0, 10], streets).bands, [], 'no plot, no band');

// The pool villa has adjacent vehicle and pedestrian gates. A decorative
// post at the centre of the street would obstruct the pedestrian access.
const entrances = [{side:'N',a:4.6,b:9.9},{side:'N',a:10.15,b:11.65}];
const front = [{side:'N',width:15}];
const named = S.streetBandLayout(plot, front, entrances);
ok(named.lamps.length === 1 && named.lamps[0].x >= 11.65 + S.LAMP_CLEAR_M - eps, 'pole clears both approaches');
eq(named.lamps, S.streetBandLayout(plot, front, [{edge:'N',from:11.65,to:10.15},{edge:'N',from:4.6,to:9.9}]).lamps, 'approved file gives identical clearance');
eq(S.streetBandLayout(plot, front, [null,{edge:'N',from:1,to:NaN},{side:'N',a:4,b:-3},{edge:'W',from:0,to:22}]).lamps,
   S.streetBandLayout(plot, front).lamps, 'bad, unrelated or distant measurements never displace a light');
for(const side of ['N','E','S','W']){
  const horizontal=side==='N'||side==='S';
  const start=horizontal?10:36, end=start+20;
  const gates=[{edge:side,from:start+1.2,to:start+9.0},{edge:side,from:start+9.25,to:start+10.75},{edge:side,from:start+11,to:end-1.2}];
  const one=S.streetBandLayout([10,36,30,56],[{side,width:15}],gates);
  const coordinate=horizontal?one.lamps[0]?.x:one.lamps[0]?.z;
  ok(one.lamps.length===1 && gates.every(g=>coordinate<=g.from-S.LAMP_CLEAR_M+eps||coordinate>=g.to+S.LAMP_CLEAR_M-eps),
     side+' on a translated lot avoids all residential gates');
}
const full=S.streetBandLayout([0,0,20,20],['N','S','W','E'].map(side=>({side,width:15})),[{side:'E',a:0,b:20}]);
eq(full.lamps.map(l=>l.side),['N','S','W'],'skip the obstructed lamp where no safe space remains');

// 4. The three.js band: one instanced draw a surface, tagged as presentation, a few thousand triangles.
const look = {assigned: [], assign(mesh, kind, options) { this.assigned.push([mesh.name, kind, options.group]); return true; }};
const planes = [new THREE.Plane(new THREE.Vector3(0, -1, 0), 100)];
const band = S.createStreetBand(S.streetBandLayout(plot, streets), {level: .2, bottom: -.1, look, clippingPlanes: planes});
eq(band.group.name, 'PQ_STREET_BAND');
const meshes = band.group.children;
ok(meshes.length === 6 && meshes.every(m => m.isInstancedMesh), 'one instanced mesh a surface: ' + meshes.map(m => m.name).join(', '));
ok([band.group, ...meshes].every(o => o.userData.presentation_context && o.userData.visual_only && o.userData.presentationOnly), 'every object is presentation only');
ok(meshes.every(m => !m.castShadow && m.material.clippingPlanes === planes), 'no cast shadow, cut with the viewer');
ok(band.triangles < 4000 && band.triangles === 12 * meshes.reduce((n, m) => n + m.count, 0), 'a few thousand triangles: ' + band.triangles);
eq(look.assigned.map(([, kind, group]) => kind + '/' + group).sort(), ['asphalt/site', 'coping/site', 'paving/site', 'steel_painted/site'], 'the realism look dresses the street');
eq(band.group.userData.acs_street_band, {sides: ['S', 'E'], widths: {S: 20, E: 12}, sources: {S: 'user', E: 'user'}, junctions: ['SE'], lamps: 2, triangles: band.triangles});
const asphalt = meshes.find(m => m.name === 'PQ_STREET_ASPHALT'), m4 = new THREE.Matrix4(), box = new THREE.Box3();
const paint=meshes.find(m=>m.name==='PQ_STREET_PAINT');
ok(asphalt.material.polygonOffset && asphalt.material.polygonOffsetUnits < 0
  && paint.material.polygonOffset && paint.material.polygonOffsetUnits < asphalt.material.polygonOffsetUnits,
  'road layers stay separate in distant warehouse views without changing true heights');
asphalt.getMatrixAt(0, m4);box.set(new THREE.Vector3(-.5, -.5, -.5), new THREE.Vector3(.5, .5, .5)).applyMatrix4(m4);
ok(Math.abs(box.min.y + .1) < 1e-6 && Math.abs(box.max.y - .23) < 1e-6, 'the street stands at its level and reaches down to the ground below it');
band.dispose();
ok(!band.group.parent, 'dispose takes it away');

// 5. «مستوى الشارع»: on the far sidewalk when the building is whole from there, else as framed.
const target = new THREE.Vector3(10, 1.6, 12.5);
const near = S.sidewalkEye(L, new THREE.Vector3(10 - 3, 1.6, 30), target, 0);
ok(near && Math.abs(near.z - (25 + 20 - .5)) < 1e-9 && Math.abs(near.y - (S.KERB_M + 1.6)) < 1e-9, 'a near eye steps back to the far sidewalk: ' + near?.toArray());
eq(S.sidewalkEye(L, new THREE.Vector3(0, 1.6, 90), target, 0), null, 'an eye framed further back stays there');
eq(S.sidewalkEye(L, new THREE.Vector3(10, 1.6, -30), target, 0), null, 'no street on the side it looks from');

// 6. The software view's flat tops and the disclosure line.
const tops = S.streetBandTops(L, -.1);
ok(tops.length === L.boxes.asphalt.length + L.boxes.paving.length + L.boxes.kerb.length + L.boxes.paint.length && tops.every(t => t.points.length === 4), 'a flat top a box (no lamps)');
const note = S.streetNote(S.streetBandLayout(plot, [{side: 'S', width: 20, source: 'user'}, {side: 'E', width: 15, source: 'assumed'}]).streets);
ok(/^الشوارع بجانب الأرض من جهة الجنوب \(عرضه ٢٠ م\) ومن جهة الشرق \(عرضه غير مذكور فرُسم ١٥ م\) للعرض فقط/.test(note) && /لا تدخل في النسخة المعتمدة ولا في التصدير/.test(note), note);
eq(S.streetNote([]), '');

console.log('PASS test_street_band_layout: ' + checks + ' checks (stated sides only, widths, layout outside the plot, junctions, lamps, presets, instancing, sidewalk eye, tops, note)');
