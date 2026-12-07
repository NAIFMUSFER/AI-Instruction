import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {execFileSync} from 'node:child_process';

// Review 90: openings one above another on the same stretch of wall (a window over
// another, a fanlight over a door) were walled up in the 3D and the glTF. The wall was
// cut one opening per position: the piece under the upper opening filled the lower one
// and the piece over the lower one filled the upper. Every 3D path now cuts each
// opening by its own sill and head: the page (wallOpenings in viewer.js), the exported
// model (acs_compiler.wall_solids, including a fanlight another room lists on the
// shared wall) and the designer kit's model (acs_designer_draw.build_model).

const src=fs.readFileSync('public/app/core/viewer.js','utf8');
const from=src.indexOf('function wallSolids('),to=src.indexOf('/* KI-25/F-42',from);
assert.ok(from>0&&to>from,'the page builds its walls with wallSolids');
const boxes=[];
const page=vm.runInNewContext(src.slice(from,to)+'\n({wallSolids,wallOpenings})',{
  addBox:(group,x,y,z,w,h,d,mat,name)=>{boxes.push({x,y,z,w,h,d,mat,name});return null;}});

const H=3.0;
const cases={
  stacked_windows:[[4,1,0.5,1.2],[4,1,1.4,2.1]],
  door_and_fanlight:[[4,1,0,2.1],[4,1,2.3,2.8]],
  window_beside_a_door_it_overlaps:[[4,1,0.9,2.1],[4.3,1,0,2.1]],
  three_in_a_chain:[[2,1,0.9,2.1],[2.6,1,0,2.1],[3.4,1.2,2.3,2.8]],
  a_wide_window_over_two:[[4,3,1.6,2.4],[3,0.8,0.3,1.2],[5,0.8,0.3,1.2]],
  // Apart along the wall: the pieces as they always were.
  apart:[[2,1,0.9,2.1],[6,1,0,2.1]],
  touching:[[2,1,0.9,2.1],[3,1,0,2.1]],
  at_the_corner:[[0.4,0.9,0,2.1]],
  past_the_end:[[7.8,1,0.9,2.1]],
  full_height:[[4,1,0,3]],
  none:[],
};
const stacked=['stacked_windows','door_and_fanlight','window_beside_a_door_it_overlaps',
  'three_in_a_chain','a_wide_window_over_two'];

const covers=(piece,u,y)=>piece[0]<u-1e-6&&u<piece[1]-1e-6&&piece[2]<y-1e-6&&y<piece[3]-1e-6;
for(const name of stacked){
  const solids=page.wallSolids(0,8,H,cases[name]);
  for(const[uc,w,bottom,top]of cases[name])
    for(const u of [uc-w/2+0.01,uc,uc+w/2-0.01])
      for(const y of [bottom+0.01,(bottom+top)/2,top-0.01])
        assert.ok(!solids.some(p=>covers(p,u,y)),`${name}: the page walls up the opening at u=${u}, y=${y}`);
}
// The wall stands between a lower opening's head and an upper one's sill.
const between=(name,u,y)=>assert.ok(page.wallSolids(0,8,H,cases[name]).some(p=>covers(p,u,y)),`${name}: wall at ${u}, ${y}`);
between('stacked_windows',4,1.3);between('stacked_windows',4,0.25);between('stacked_windows',4,2.5);
between('door_and_fanlight',4,2.2);between('door_and_fanlight',4,2.9);

// The page's own wall boxes, through wallOpenings, on a wall along z standing at x=1.
boxes.length=0;
page.wallOpenings({},'z',1,0,8,10,H,0.2,cases.stacked_windows,'F0','r','wE',null,false);
assert.ok(boxes.length>0&&boxes.every(b=>b.name.startsWith('WALL|F0|r|wE')));
for(const y of [10.85,11.75])
  assert.ok(!boxes.some(b=>Math.abs(b.z-4)<b.d/2-1e-6&&Math.abs(b.y-y)<b.h/2-1e-6),`the page walls up y=${y}`);
console.log('PASS the page cuts each stacked opening by its own sill and head');

// The exported model's walls, piece for piece the page's (the twins agree).
const py=String.raw`
import json, os, sys, tempfile
import acs_compiler as C
import acs_designer_draw as K
cases = json.loads(sys.stdin.read())
out = {"solids": {k: C.wall_solids(0.0, 8.0, 3.0, [tuple(o) for o in v]) for k, v in cases.items()}}

def window(id_, edge, offset, sill, height):
    return {"id": id_, "edge": edge, "offset": offset, "width": 1.0, "sill": sill, "height": height}

rooms = [{"id": "a", "name": "غرفة", "role": "bedroom", "rect": [0, 0, 8, 6],
          "windows": [window("low", "N", 2.0, 0.5, 0.7), window("high", "N", 2.0, 1.4, 0.7),
                      window("fan", "S", 4.0, 2.3, 0.5)],
          "doors": [{"id": "d", "edge": "S", "offset": 4.0, "width": 1.0, "height": 2.1},
                    {"id": "ab", "edge": "E", "offset": 3.0, "width": 1.0, "height": 2.1}]},
         {"id": "b", "name": "الصالة", "role": "living", "rect": [8, 0, 5, 6],
          "windows": [window("over_ab", "W", 3.0, 2.3, 0.5)]}]
building = {"meta": {"type": "residential", "name": "test"}, "wall_t": 0.2, "wall_h": 3.0,
            "floor_height": 3.2, "site": {"w": 30, "d": 25},
            "levels": [{"id": "L0", "index": 0, "template": "g"}], "floors": {"g": {"rooms": rooms}}}
folder = tempfile.mkdtemp(prefix="acs-stacked-")
path = os.path.join(folder, "model.gltf")
C.compile_building(json.loads(json.dumps(building)), path)
with open(path, encoding="utf-8") as f:
    gltf = json.load(f)
os.remove(path); os.rmdir(folder)
walls = []
for node in gltf["nodes"]:
    if node["name"].startswith("WALL|"):
        acc = gltf["accessors"][gltf["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
        walls.append([node["name"], acc["min"], acc["max"]])
out["gltf_walls"] = walls
design = K.Design(json.loads(json.dumps(building)))
model = K.build_model(design)
out["kit"] = [[b[1]] + list(b[2:]) for b in model.boxes if b[0] == "L0" and b[1] in ("wall_ext", "wall_int", "glass")]
out["kit_openings"] = [o["item"]["id"] for o in design.floor(design.levels[0]).openings]
print(json.dumps(out))
`;
const result=JSON.parse(execFileSync('python3',['-c',py],{input:JSON.stringify(cases),encoding:'utf8',
  env:{...process.env,PYTHONPATH:process.cwd()},stdio:['pipe','pipe','inherit']}).trim().split('\n').pop());
const round=list=>Array.from(list,p=>Array.from(p,v=>Math.round(v*1e9)/1e9));
for(const name of Object.keys(cases))
  assert.deepEqual(round(page.wallSolids(0,8,H,cases[name])),round(result.solids[name]),`${name}: the page and the export cut alike`);
console.log('PASS the page and the exported model cut the same wall pieces ('+Object.keys(cases).length+' walls)');

// Points inside each opening, in the building's coordinates (x, y, z).
const inside=(x,y,z,[lo,hi])=>lo[0]<x-1e-6&&x<hi[0]-1e-6&&lo[1]<y-1e-6&&y<hi[1]-1e-6&&lo[2]<z-1e-6&&z<hi[2]-1e-6;
const openings={
  'the low window':[2,0.85,0],'the high window':[2,1.75,0],
  'the door':[4,1.0,6],'the fanlight over the door':[4,2.55,6],
  'the door to the hall':[8,1.0,3],'the fanlight the hall lists over that door':[8,2.55,3],
};
for(const[what,[x,y,z]]of Object.entries(openings)){
  const blocked=result.gltf_walls.filter(([,lo,hi])=>inside(x,y,z,[lo,hi]));
  assert.deepEqual(blocked.map(w=>w[0]),[],`the exported glTF walls up ${what}`);
}
assert.ok(result.gltf_walls.some(([,lo,hi])=>inside(2,1.3,0,[lo,hi])),'the glTF wall stands between the two windows');
console.log('PASS the exported glTF leaves every stacked opening open');

// The designer kit's model: a fanlight over a door, and (review 93) a window over another.
// The kit keeps both windows (review 93: it once kept the low one as if listed twice).
assert.deepEqual(result.kit_openings,['d','ab','low','high','fan','over_ab']);
const kitOpen={
  'the low window':[2,0.85,0],'the high window':[2,1.75,0],
  'the door':[4,1.0,6],'the fanlight over the door':[4,2.55,6],
  'the door to the hall':[8,1.0,3],'the fanlight the hall lists over that door':[8,2.55,3],
};
for(const[what,[x,y,z]]of Object.entries(kitOpen)){
  const walls=result.kit.filter(b=>b[0]!=='glass'&&inside(x,y,z,[b.slice(1,4),b.slice(4,7)]));
  assert.deepEqual(walls,[],`the kit's model walls up ${what}`);
  if(what.includes('window')||what.includes('fanlight'))
    assert.ok(result.kit.some(b=>b[0]==='glass'&&b[2]<y&&y<b[5]&&b[1]<x+0.1&&x-0.1<b[4]&&b[3]<z+0.1&&z-0.1<b[6]),
      `the kit glazes ${what}`);
}
assert.ok(result.kit.some(b=>b[0]!=='glass'&&inside(2,1.3,0,[b.slice(1,4),b.slice(4,7)])),'the kit\'s wall stands between the two windows');
console.log(`PASS the designer kit's model leaves ${Object.keys(kitOpen).length} stacked openings open`);
