import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {execFileSync} from 'node:child_process';

// Owner journey 2026-11-30 (J3-3): the 4.00 m open passage was built as a wooden
// door leaf. The page's 3D (buildRoom in viewer.js) keeps an inline twin of
// acs_geometry_contract.open_passage; run the shipped builder with a recording sink.
const src=fs.readFileSync('public/app/core/viewer.js','utf8');
const build=src.slice(src.indexOf('function roomOpenings('),src.indexOf('/* ===',src.indexOf('function buildRoom(')));
const tags=[];
const context={acsRoomRect:r=>r.rect,acsList:(r,k)=>r[k]||[],normHex:s=>s||null,normEdge:e=>e,ROLE_COLOR:{},acsCapList:a=>a,
  SCENE_LIMITS:{},ADMIN_ROLES:{},openU:(e,[x,z],o)=>(e==='N'||e==='S'?x:z)+o,edgeGeom:()=>['x',0,0,5],
  wallOpenings:()=>{},dockOpenings:()=>({N:[],S:[],E:[],W:[]}),slabStrips:()=>[],
  addBox:(group,...args)=>{tags.push(args[7]);return null;}};
const buildRoom=vm.runInNewContext(build+'\nbuildRoom',context);
const cases=[
  [{width:4.0,material:'wood'},false],[{width:2.9},false],[{width:2.4},false],[{width:0.9},false],
  [{width:1.2,name:'فتحة المطبخ'},false],[{width:1.0,kind:'opening'},false],[{width:0.9,leaf:false},false],
  [{width:3.0,kind:'garage'},false],[{width:3.6,kind:'sliding'},false],[{width:3.2,material:'glass'},false],
  [{width:3.6},true],[{width:3.6,kind:'opening'},true],
];
const python=JSON.parse(execFileSync('python3',['-c',
  'import json,sys; from acs_geometry_contract import open_passage as p; '
  +'print(json.dumps([p(d,i) for d,i in json.loads(sys.stdin.read())]))'],{input:JSON.stringify(cases),encoding:'utf8'}));
cases.forEach(([door,industrial],k)=>{
  tags.length=0;
  buildRoom({},{id:'r',rect:[0,0,6,6],walls:'full',doors:[Object.assign({edge:'S',offset:3},door)]},'F0',0,
    {wall_h:3,wall_t:.2,industrial});
  const leaf=tags.some(tag=>tag.startsWith('DOOR|'));
  assert.equal(leaf,!python[k],JSON.stringify([door,industrial])+': the page and the exports agree on a leaf');
});
assert.deepEqual(python,[true,true,false,false,true,true,true,false,false,false,false,true]);
console.log('PASS: the page 3D builds no leaf in an opening, by the same rule as the sheets, IFC and glTF');
