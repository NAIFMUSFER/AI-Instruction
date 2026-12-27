import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {execFileSync} from 'node:child_process';
import * as THREE from 'three';

// Audit of 25 Dec 2026: a draft's 3D put the racks, production lines, lanes, stations and
// parking zones of a factory, an office or a basement at the corner of their room, at a size
// nobody gave, and a station against its wall (x or z of 0) half a metre off it. The import
// now reads the design's own rectangle for every building type; run the page's shipped builders
// (public/app/core/viewer.js) on that model and measure what they draw.
const models=JSON.parse(execFileSync('python3',['-c',`
import json, sys
sys.path[:0] = [".", "tests/remediation"]
import acs_agent_designer as D
from test_designer_item_places import DRAWN, TYPES, plant
print(json.dumps({"drawn": [[*k, list(v)] for k, v in DRAWN.items()],
                  "models": {t: D.normalise_building(plant(t)) for t in TYPES}}))
`],{encoding:'utf8',env:{...process.env,ACS_ENV:'test'}}));

const src=fs.readFileSync('public/app/core/viewer.js','utf8');
const between=(from,to)=>{const a=src.indexOf(from);assert.ok(a>=0,from);const b=src.indexOf(to,a);assert.ok(b>a,to);return src.slice(a,b);};
const pbr=fs.readFileSync('public/app/generated/pbr.js','utf8');
const fn=name=>{const at=pbr.indexOf(`function ${name}(`);assert.ok(at>=0,name);return pbr.slice(at,pbr.indexOf('\nfunction ',at+1));};
const {pqRackBlock}=vm.runInNewContext(between('function _pyRound(','\n}')+'\n}\n'+['_pqNum','_pqQ','pqIssue','pqRackBlock'].map(fn).join('\n')+'\n({pqRackBlock})');
const context={LANE_MAT:{},__ACS_LATE:{pqRackBlock},DQ:(v,min,max)=>Math.max(min,Math.min(v,max)),acsBuildDefect:()=>{},
  SCENE_LIMITS:new Proxy({},{get:()=>1e6}),
  acsList:(room,key)=>room[key]||[],acsCapList:list=>list,acsFit:n=>n,
  acsCount:(n,least)=>Math.max(least,Math.floor(+n||least)),normHex:()=>null,
  addBox:(group,cx,cy,cz,sx,sy,sz,mat,name)=>{
    const mesh=new THREE.Mesh(new THREE.BoxGeometry(sx,sy,sz));mesh.position.set(cx,cy,cz);mesh.name=name;group.add(mesh);return mesh;}};
const builders=vm.runInNewContext(between('function acsPlace(','\n')+'\n'+between('const RACK_DEF=','};')+'};\n'+between('function buildRacks(','/* أرصفة التحميل: باب منزلق')+
  '\n({buildRacks,buildLanes,buildStations})',context);

function extent(group,starts){
  const box=new THREE.Box3();
  group.updateMatrixWorld(true);
  group.traverse(mesh=>{if(mesh.isMesh&&starts.some(s=>mesh.name.split('|')[3]===s||s.endsWith('*')&&mesh.name.split('|')[3].startsWith(s.slice(0,-1))))box.expandByObject(mesh);});
  return box.isEmpty()?null:[box.min.x,box.min.z,box.max.x-box.min.x,box.max.z-box.min.z];
}
const names={racks:i=>[`rack${i}r*`],lanes:i=>[`lane${i}`,`conv${i}`],stations:i=>[`st${i}_*`]};
let checked=0;
for(const [type,model] of Object.entries(models.models)){
  for(const floor of Object.values(model.floors))for(const room of floor.rooms){
    const group=new THREE.Group();
    for(const build of Object.values(builders))build(group,room,'F0',0,{wall_h:8});
    for(const [rid,collection,id,rect] of models.drawn.filter(row=>row[0]===room.id)){
      const index=room[collection].findIndex(item=>item.id===id);
      assert.ok(index>=0,`${type}: ${id} is kept`);
      const got=extent(group,names[collection](index));
      assert.ok(got,`${type}: ${rid}/${id} is drawn`);
      rect.forEach((want,k)=>assert.ok(Math.abs(got[k]-want)<=0.15,`${type}: ${rid}/${id} drawn at ${got.map(v=>v.toFixed(2))}, designed at ${rect}`));
      checked++;
    }
  }
}
assert.equal(checked,models.drawn.length*Object.keys(models.models).length);
console.log(`PASS: ${checked} racks, lines, lanes, stations and parking zones drawn where the design put them, in ${Object.keys(models.models).length} building types`);
