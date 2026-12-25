'use strict';
// openAir and wallEdges (public/app/core/room-dimensions.mjs) as source, for the tests that run the app's files
// joined in one scope: the rest of that file declares names (EDGES, ...) the others declare too.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
function openAirSource(){
  const text=fs.readFileSync(path.join(__dirname,'../../public/app/core/room-dimensions.mjs'),'utf8');
  const words=text.indexOf('const OPEN_WORDS'),end=text.indexOf('const TOL',words),at=text.indexOf('export function openAir'),close=text.indexOf('\n}',at)+2;
  assert.ok(words>0&&end>words&&at>end&&close>at,'openAir and its word lists are found');
  return text.slice(words,end)+text.slice(at,close).replace('export ','');
}
function wallEdgesSource(){
  const text=fs.readFileSync(path.join(__dirname,'../../public/app/core/room-dimensions.mjs'),'utf8');
  const edges=/^(?:export )?const EDGES *=.*$/m.exec(text),admin=/^const ADMIN *=.*$/m.exec(text);
  const at=text.indexOf('export function wallEdges'),close=text.indexOf('\n}',at)+2;
  assert.ok(edges&&admin&&at>0&&close>at,'wallEdges and its word lists are found');
  return [edges[0],admin[0],text.slice(at,close)].join('\n').replaceAll('export ','')+'\n';
}
module.exports={openAirSource,wallEdgesSource};
