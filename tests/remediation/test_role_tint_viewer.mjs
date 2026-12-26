import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {execFileSync} from 'node:child_process';

// Owner, project k V3 (2026-12-08): the 3D of his villa showed a saturated blue wall block
// on the first floor (the «المستودع», role storage) and blue bands round its porch and
// covered walk (walls "none"). ROLE_COLOR is the warehouse zone code; the page's buildRoom
// painted it on every building while the exported glTF kept it to industrial ones (J3-5).
// Run the shipped builder with the shipped ROLE_COLOR and compare with acs_compiler.
const src=fs.readFileSync('public/app/core/viewer.js','utf8');
const table=name=>vm.runInNewContext('('+src.slice(src.indexOf(`const ${name}={`)+`const ${name}=`.length,src.indexOf('};',src.indexOf(`const ${name}={`))+1)+')');
const walls=src.slice(src.indexOf('function wallSolids('),src.indexOf('/* KI-25/F-42',src.indexOf('function wallSolids(')));
const build=src.slice(src.indexOf('function roomOpenings('),src.indexOf('/* ===',src.indexOf('function buildRoom(')));
const parts=[];
const {buildRoom}=vm.runInNewContext(walls+'\n'+build+'\n({buildRoom})',{
  ROLE_COLOR:table('ROLE_COLOR'),ADMIN_ROLES:table('ADMIN_ROLES'),
  acsRoomRect:r=>r.rect,acsList:(r,k)=>r[k]||[],acsCapList:a=>a,SCENE_LIMITS:{},normEdge:e=>e,
  normHex:h=>/^#[0-9a-f]{6}$/i.test(String(h||''))?String(h).toLowerCase():null,
  openU:(e,[x,z],o)=>(e==='N'||e==='S'?x:z)+o,
  edgeGeom:(e,[x,z,w,d])=>e==='N'?['x',z,x,x+w]:e==='S'?['x',z+d,x,x+w]:e==='W'?['z',x,z,z+d]:['z',x+w,z,z+d],
  dockOpenings:()=>({N:[],S:[],E:[],W:[]}),slabStrips:()=>[],
  addBox:(group,cx,cy,cz,ex,ey,ez,mat,name,shadow,tint)=>{parts.push([name,tint?mat+'@'+tint:mat]);return null;}});

// Rooms apart from each other, so each builds its own walls in both builders.
const rooms=[
  {id:'store',role:'storage',rect:[1,1,3,3]},
  {id:'shelves',role:'storage',walls:'full',rect:[6,1,3,3]},
  {id:'office',role:'office',rect:[11,1,3,3],wall_color:'#c0a080'},
  {id:'porch',role:'porch',walls:'none',rect:[1,6,4,2]},
  {id:'walk',role:'bulk',walls:'none',rect:[6,6,4,2]},
  {id:'pergola',role:'porch',walls:'none',rect:[11,6,4,2],wall_color:'#c0a080'},
].map(r=>({doors:[],windows:[],...r}));
const kinds=new Set(['WALL','FLOOR']);
function page(type){
  parts.length=0;const industrial=/warehouse|industrial|factory|logistic/.test(type);
  for(const room of rooms)buildRoom({},structuredClone(room),'F0',0,{wall_h:3,wall_t:.2,industrial});
  const out={};
  for(const [name,mat] of parts){const [kind,,room]=name.split('|');if(kinds.has(kind))(out[room]??=new Set()).add(mat);}
  return Object.fromEntries(Object.entries(out).map(([k,v])=>[k,[...v].sort()]));
}
const exported=JSON.parse(execFileSync('python3',['-c',`
import json, sys, tempfile
from pathlib import Path
import acs_compiler as C
rooms = json.loads(sys.stdin.read())
result = {}
for kind in ("villa", "warehouse"):
    model = {"meta": {"type": kind}, "site": {"w": 20, "d": 12}, "wall_h": 3, "wall_t": 0.2,
             "levels": [{"index": 0, "template": "g"}], "floors": {"g": {"rooms": rooms}}}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "m.gltf"
        C.compile_building(model, path)
        g = json.loads(path.read_text())
    out = {}
    for n in g["nodes"]:
        bits = n["name"].split("|")
        # The envelope the drawings close round a wall-less room ("env" pieces) is the
        # compiler's alone (plain wall); the page draws the room's own parts.
        if "mesh" in n and bits[0] in ("WALL", "FLOOR") and bits[2] in {r["id"] for r in rooms} \\
                and not bits[3].startswith("env"):
            out.setdefault(bits[2], set()).add(g["materials"][g["meshes"][n["mesh"]]["primitives"][0]["material"]]["name"])
    result[kind] = {k: sorted(v) for k, v in out.items()}
print(json.dumps(result))
`],{input:JSON.stringify(rooms),encoding:'utf8'}));

const villa=page('villa'),warehouse=page('warehouse');
assert.deepEqual(villa.store,['wall'],'a villa storeroom is walled in plaster, not the zone blue');
assert.deepEqual(villa.shelves,['wall'],'walled explicitly, the same');
assert.deepEqual(villa.office,['wall@#c0a080'],'a colour the owner asked for stays');
assert.deepEqual(villa.porch,['floor'],'a villa porch has no blue zone band');
assert.deepEqual(villa.walk,['floor'],'nor a zone-coloured one');
assert.deepEqual(villa.pergola,['paint_zone@#c0a080'],'an asked colour still marks it');
assert.deepEqual(warehouse.store,['paint_zone@#2563eb'],'a warehouse storage zone is open and painted its code');
// A real factory (2026-12-23) had its two stores on the street: the front was painted the zone blue.
assert.deepEqual(warehouse.shelves,['wall'],'a walled one is a wall: the code is floor paint');
assert.deepEqual(warehouse.office,['wall@#c0a080']);
assert.deepEqual(warehouse.porch,['paint_zone@#2563eb'],'an open zone without a coded role takes the default blue');
assert.deepEqual(warehouse.walk,['paint_zone@#1d4ed8'],'a bulk zone its own code');
for(const [type,got] of [['villa',villa],['warehouse',warehouse]])
  assert.deepEqual(got,exported[type],type+': the page 3D and the exported glTF agree on every wall and band colour');
console.log('PASS: the zone colours stay in industrial buildings, the same in the page 3D and the glTF');
