import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

// Owner 2026-11-29: «أضف مسبح» added a pool to the site (site.garden) and the
// ground-floor plan drew only rooms, so the edit looked lost. siteFeatures reads
// both shapes the designer writes: site.garden/paths/gates and site.features.
const source = fs.readFileSync('public/app/ui/connected-workspace.mjs', 'utf8');
const start = source.indexOf('const SITE_STYLE=');
const end = source.indexOf('function drawSiteFeatures(');
assert.ok(start > 0 && end > start, 'the site reader is found');
const context = vm.createContext({});
vm.runInContext(source.slice(start, end).replace('export function siteFeatures', 'function siteFeatures') + ';globalThis.siteFeatures=siteFeatures;', context);
const kinds = list => list.map(f => [f.kind, f.name]);

// The owner's V2 (garden, paths, gates), as saved by the edit.
const owner = {w: 20, d: 25,
  gates: [{x: 9, id: 'gate_guest', edge: 'N', name: 'بوابة الضيوف', width: 1.2}, {x: 15, id: 'gate_car', edge: 'N', name: 'بوابة السيارات', width: 5.4}],
  paths: [{id: 'path_guest', rect: [8.3, 0, 1.4, 6]}],
  garden: [{id: 'garden_lawn', name: 'الحديقة الخلفية', rect: [0.2, 18.2, 9.2, 6.6]},
           {id: 'play_area', name: 'منطقة لعب الأطفال', rect: [15.4, 18.6, 4.2, 6]},
           {id: 'pool_1', kind: 'pool', name: 'مسبح', rect: [9.6, 21.4, 5, 3], depth_m: 1.4}]};
assert.deepEqual(JSON.parse(JSON.stringify(kinds(context.siteFeatures(owner)))), [
  ['green', 'الحديقة الخلفية'], ['green', 'منطقة لعب الأطفال'], ['pool', 'مسبح'], ['paving', ''],
  ['gate', 'بوابة الضيوف'], ['gate', 'بوابة السيارات']]);
console.log('PASS: the pool, gardens, path and gates of the owner\'s edited villa are read');

// The pilot villa's site.features: the pool deck is a deck, not a second pool.
const pilot = {w: 20, d: 30, features: [
  {id: 'pool', name: 'مسبح', role: 'pool', rect: [6, 23, 8, 4], depth: 1.5},
  {id: 'pool_deck', name: 'سطح المسبح', role: 'deck', rect: [4.5, 22, 11, 6]},
  {id: 'parking', name: 'موقف سيارتين (مظلة)', role: 'parking', rect: [12.6, 0.4, 5.2, 5.3]},
  {id: 'gate_main', name: 'بوابة رئيسية', role: 'gate', edge: 'N', x: 10.2, width: 1.2}]};
assert.deepEqual(JSON.parse(JSON.stringify(context.siteFeatures(pilot).map(f => f.kind))), ['pool', 'deck', 'paving', 'gate']);
console.log('PASS: site.features are read too, and «سطح المسبح» is the deck');

// Nothing is invented from a malformed site.
assert.deepEqual(JSON.parse(JSON.stringify(context.siteFeatures({garden: [{name: 'x', rect: [0, 0, -1, 2]}, null, 'pool'], features: 'no'}))), []);
assert.deepEqual(JSON.parse(JSON.stringify(context.siteFeatures(undefined))), []);
console.log('PASS: a malformed site draws nothing');
