// Real furniture in the furnished show (owner, 2026-12-08: "put real furniture in, like the
// video"): Poly Haven's CC0 pieces and ACS's own stand in for some drawn shapes. Pure Node: no browser, no
// network; the pieces here are made of boxes the size of the real ones.
//  - which piece stands in for which item, and that the design's own pieces keep their shape;
//  - a piece is placed in its item's place, turn and box; the plan, the item count and the
//    colliders are the same with or without pieces;
//  - a set spends at most its triangle budget on pieces (less at the lighter detail of a phone or
//    a large building), kinds taken in order, and a phone fetches only the kinds that fit;
//  - one instanced mesh per piece part and storey, marked presentation-only, ceilings marked;
//  - disposing a set never disposes a piece's own geometry (the next set reuses it);
//  - the files the page fetches are listed with their CC0 source and pass the tool's check.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {execFileSync} from 'node:child_process';
import * as THREE from 'three';
import {stageBuilding} from '../../public/app/render/staging-plan.mjs';
import {createStaging} from '../../public/app/render/staging.mjs';
import {FURNITURE_MANIFEST,PIECE_TRIANGLES,PIECE_ORDER,modelFor,modelsWanted,piecesFor,pendantGlobes,fitScale,TALL,plantScale,pieceOf,loadFurniture,furnitureFor,forgetFurniture} from '../../public/app/render/furniture-models.mjs';

const door=(edge,offset,width=.9)=>({edge,offset,width});
const win=(edge,offset,width=1.6)=>({edge,offset,width,sill:.9,height:1.4});
const room=(id,name,role,rect,doors=[],windows=[],extra={})=>({id,name,role,rect,doors,windows,...extra});
const HOME={meta:{name:'بيت القطع',type:'residential'},floor_height:3.2,wall_h:3,wall_t:.2,
  levels:[{index:0,template:'G'},{index:1,template:'U'}],
  floors:{
    G:{rooms:[
      room('living','الصالة','living',[0,0,5.4,4.6],[door('S',1.2)],[win('N',2.7,2)]),
      room('hall','الممر','corridor',[0,4.6,10,1.6],[door('N',1.2),door('N',6.4),door('S',2)]),
      room('dining','غرفة الطعام','dining',[5.4,0,4.6,4.6],[door('S',1)],[win('N',2.3,1.8)]),
      room('given','غرفة جلوس','living',[0,6.2,5.2,4.2],[door('N',2.4)],[win('S',2.6,1.8)],
        {objects:[{kind:'sofa',name:'كنبة',x:2.6,z:3.5,w:2.2,d:.9,h:.8,rot:180},{kind:'chair',name:'كرسي',x:1,z:1,w:.5,d:.5,h:.9}]}),
    ]},
    U:{rooms:[
      room('master','غرفة نوم ماستر','bedroom',[0,0,5.2,4.8],[door('S',1.2)],[win('N',2.6,1.8)]),
      room('bed2','غرفة نوم 2','bedroom',[5.2,0,4,4.2],[door('S',1)],[win('N',2,1.5)]),
    ]},
  }};

// Boxes the size of the real pieces (front +z), each piece two parts, as the files have.
const SIZES={armchair:[.82,1.02,.99],dining_chair:[.43,.97,.58],coffee_long:[.6,.39,1.2],coffee_round:[1.3,.49,1.3],
  side_table:[.55,.55,.45],pendant:[.43,.95,.43],plant_tall:[.7,.84,.65],plant_small:[.17,.27,.18],
  sofa:[1,.5,.45],bed:[.89,.53,1],wc:[.44,1,.79],forklift:[.34,.77,.95]};
// ----------------------------------------------------------- which piece ----
assert.equal(modelFor({kind:'armchair',w:.84,d:.84}),'armchair');
assert.equal(modelFor({kind:'sofa',w:1.1,d:.8}),'armchair','a sofa drawn as an armchair takes the armchair');
assert.equal(modelFor({kind:'sofa',w:2.2,d:.94}),'sofa');
assert.equal(modelFor({kind:'sofa',w:3.6,d:.94}),null,'a very long sofa keeps its drawn shape: the piece would be stretched');
assert.equal(modelFor({kind:'bed',w:1.8,d:2.1}),'bed');
assert.equal(modelFor({kind:'bed',w:1,d:2}),null,'a single bed keeps its drawn shape');
assert.equal(modelFor({kind:'bed',w:1.8,d:2.1,clinical:true}),null,'and so does a patient\'s bed');
assert.equal(modelFor({kind:'wc',w:.78,d:.7}),'wc');
assert.equal(modelFor({kind:'wc',w:.3,d:.5}),null,'no WC squeezed into a place too small for one');
assert.equal(modelFor({kind:'forklift',w:1.2,d:2.6}),'forklift');
assert.equal(modelFor({kind:'chair',w:.46,d:.5}),'dining_chair');
assert.equal(modelFor({kind:'chair',w:.5,d:.5,given:true}),'dining_chair','a chair the design holds is a chair');
for(const [kind,w,d] of [['sofa',2.2,.94],['bed',1.8,2.1],['wc',.4,.7]])assert.equal(modelFor({kind,w,d,given:true}),kind,'a plain likeness of what the design holds');
for(const [kind,w,d] of [['nightstand',.5,.42],['sofa',1.1,.8]])assert.equal(modelFor({kind,w,d,given:true}),null,'other pieces the design holds keep their drawn shape');
assert.equal(modelFor({kind:'coffee',w:.7,d:.7,square:true}),null,'the majlis table with its tray keeps its shape');
assert.equal(modelFor({kind:'coffee',w:1.15,d:.6}),'coffee_long');
assert.equal(modelFor({kind:'coffee',w:.8,d:.7}),'coffee_round');
assert.equal(modelFor({kind:'plant',w:.5,d:.5,h:1.5}),'plant_tall');
assert.equal(modelFor({kind:'plant',w:.3,d:.3,h:.5}),'plant_small');
assert.equal(modelFor({kind:'nightstand',w:.5,d:.42}),'side_table');
assert.equal(modelFor({kind:'pendant',w:1.2}),'pendant');
for(const kind of ['wardrobe','kitchen_run','tvunit','majlis','rug'])assert.equal(modelFor({kind,w:1,d:1}),null,kind);

// a sofa of 2.6 m is as high as one of 2 m
assert.ok(fitScale(SIZES.sofa,2.6,.94,{tall:TALL.sofa})[1]*SIZES.sofa[1]<=TALL.sofa+1e-9&&TALL.sofa<.95,'a long sofa grows wider, not taller');
// fitting: the box, unless that stretches the piece; plants keep their shape
assert.deepEqual(fitScale([1,1,1],1.1,.9).map(v=>+v.toFixed(3)),[1.1,.995,.9]);
{const s=fitScale([1,1,1],2,.5);assert.ok(s[0]===.5&&s[1]===.5&&s[2]===.5,'a stretch past 1.3 scales alike in every direction, inside the box');}
{const s=plantScale([.7,.84,.65],.5,.5,1.5);assert.ok(s[0]*.7<=.5*1.25+1e-9&&s[2]*.65<=.5*1.25+1e-9,'a plant is never much wider than its corner');}

// -------------------------------------------------------- pieces in a set ----
const made=[];
function fakePiece(name){
  const [x,y,z]=SIZES[name],scene=new THREE.Group();
  const a=new THREE.Mesh(new THREE.BoxGeometry(x,y*.6,z),new THREE.MeshStandardMaterial({name:name+'_a'}));a.position.set(.3,y*.3+.1,-.2);
  const b=new THREE.Mesh(new THREE.BoxGeometry(x,y*.4,z),new THREE.MeshStandardMaterial({name:name+'_b'}));b.position.set(.3,y*.8+.1,-.2);
  scene.add(a,b);const p=pieceOf(name,scene);made.push(p);return p;
}
const models=new Map(Object.keys(SIZES).map(n=>[n,fakePiece(n)]));
for(const p of models.values()){
  const box=new THREE.Box3();for(const part of p.parts)box.union(part.geometry.boundingBox);
  assert.ok(Math.abs(box.min.y)<1e-6&&Math.abs(box.min.x+box.max.x)<1e-6&&Math.abs(box.min.z+box.max.z)<1e-6,`${p.name}: centred, standing on y=0`);
  assert.deepEqual(p.size.map(v=>+v.toFixed(3)),SIZES[p.name].map(v=>+v.toFixed(3)));
}
const plan=stageBuilding(HOME),wanted=modelsWanted(plan);
for(const name of ['armchair','dining_chair','coffee_long','nightstand'.length?'side_table':'','pendant','plant_tall'])assert.ok(wanted.has(name),`the plan wants ${name}: ${[...wanted]}`);

const drawn=createStaging(plan,{seed:3}),real=createStaging(plan,{seed:3,models});
assert.equal(drawn.stats.pieces,0);
assert.ok(real.stats.pieces>=8,`pieces stand in: ${real.stats.pieces}`);
assert.equal(real.stats.items,drawn.stats.items,'every item is drawn once, as a piece or as a shape');
assert.deepEqual(real.colliders,drawn.colliders,'the colliders are the items\' boxes, with or without pieces');
const pieceMeshes=[];real.group.traverse(o=>{if(o.isInstancedMesh)pieceMeshes.push(o);});
assert.ok(pieceMeshes.length>0&&pieceMeshes.every(m=>m.userData.presentationOnly&&m.userData.presentation_context&&m.userData.staging&&m.name.startsWith('PQ_STAGING|')&&m.userData.surface==='piece'),
  'each piece part is one instanced mesh, marked as presentation');
assert.ok(pieceMeshes.filter(m=>m.userData.piece==='pendant').every(m=>m.userData.ceiling),'a hung piece goes with the ceiling when a storey is opened');
assert.ok(real.stats.triangles<drawn.stats.triangles*4,`pieces keep the set light: ${drawn.stats.triangles} -> ${real.stats.triangles} triangles`);

// each piece stands in its item's place, inside its item's box
const items=[];
for(const entry of plan.rooms)for(const item of entry.items){
  const name=modelFor(item);if(!name||item.kind==='pendant')continue;
  items.push({x:entry.room.x+item.x,y:entry.room.y,z:entry.room.z+item.z,item,name,level:'F'+entry.room.level});
}
const m=new THREE.Matrix4(),p=new THREE.Vector3(),q=new THREE.Quaternion(),s=new THREE.Vector3(),box=new THREE.Box3();
for(const mesh of pieceMeshes.filter(x=>x.userData.piece!=='pendant'&&x.name.endsWith('|0'))){
  const floor=mesh.name.split('|')[1],here=items.filter(i=>i.name===mesh.userData.piece&&i.level===floor);
  assert.equal(mesh.count,here.length,`${mesh.name}: one instance per item (${here.length})`);
  for(let k=0;k<mesh.count;k++){
    mesh.getMatrixAt(k,m);m.decompose(p,q,s);
    const at=here.find(i=>Math.hypot(i.x-p.x,i.z-p.z)<1e-6&&Math.abs(i.y-p.y)<1e-6);
    assert.ok(at,`${mesh.name}#${k} stands on an item's spot (${p.x.toFixed(2)},${p.z.toFixed(2)})`);
    // the whole piece, turned and scaled, within its item's footprint, in the item's own frame
    // (a plant may reach a quarter further)
    const piece=models.get(mesh.userData.piece),grow=mesh.userData.piece.startsWith('plant')?1.25:1;
    const local=new THREE.Matrix4().makeRotationY(at.item.rot||0).setPosition(at.x,at.y,at.z).invert().multiply(m);
    box.makeEmpty();for(const part of piece.parts)box.union(part.geometry.boundingBox.clone().applyMatrix4(local));
    assert.ok(box.max.x-box.min.x<=at.item.w*grow+1e-6&&box.max.z-box.min.z<=at.item.d*grow+1e-6&&Math.abs(box.max.x+box.min.x)<1e-6&&Math.abs(box.max.z+box.min.z)<1e-6,
      `${mesh.name}#${k} fits its item's box ${at.item.w}x${at.item.d}: ${(box.max.x-box.min.x).toFixed(3)}x${(box.max.z-box.min.z).toFixed(3)}`);
    box.makeEmpty();for(const part of piece.parts)box.union(part.geometry.boundingBox.clone().applyMatrix4(m));
    assert.ok(Math.abs(box.min.y-at.y)<1e-6,`${mesh.name}#${k} stands on the floor`);
  }
}
// a lamp still stands on a nightstand that had one
{const one={rooms:[{room:{id:'x',level:0,x:0,y:0,z:0,w:3,d:3,h:3},items:[{kind:'nightstand',x:1,z:.3,w:.5,d:.42,h:.5,lamp:true}]}]};
 const glow=g=>{let n=0;g.traverse(o=>{if(o.isMesh&&o.userData.surface==='glow')n+=o.userData.triangles;});return n;};
 const a=createStaging(one,{}),b=createStaging(one,{models});
 assert.equal(b.stats.pieces,1);assert.ok(glow(a.group)>0&&glow(b.group)===glow(a.group),'the bedside lamp is drawn on the piece as on the shape');
 a.dispose();b.dispose();}
// night: the real pendant's globe lights up with the lamps
real.setNight(1);
assert.ok(pieceMeshes.filter(x=>x.userData.piece==='pendant').some(x=>x.material.emissiveIntensity>.5),'at night the hung globes glow');
real.setNight(0);

// the budget: a house's few pieces fit at either detail; pieces too heavy for it keep their shapes
{const light=createStaging(plan,{seed:3,detail:.5,models});assert.equal(light.stats.pieces,real.stats.pieces,'a house\'s pieces fit the lighter budget too');light.dispose();}
{const heavy=new Map([...models].map(([n,p])=>[n,{...p,triangles:PIECE_TRIANGLES.full}]));
 const one=createStaging(plan,{seed:3,models:heavy});
 assert.ok(one.stats.pieces>0&&one.stats.pieces<real.stats.pieces,`only the first kind that fits is drawn: ${one.stats.pieces} of ${real.stats.pieces}`);
 const kinds=new Set();one.group.traverse(o=>{if(o.isInstancedMesh)kinds.add(o.userData.piece);});
 assert.deepEqual([...kinds],[PIECE_ORDER.find(n=>items.filter(i=>i.name===n).length===1)],'the first kind in order that fits, and no other');
 assert.equal(one.stats.items,drawn.stats.items,'the rest keep their drawn shapes');one.dispose();
 const none=createStaging(plan,{seed:3,models:new Map([...models].map(([n,p])=>[n,{...p,triangles:PIECE_TRIANGLES.full+1}]))});
 assert.equal(none.stats.pieces,0,'a piece heavier than the whole budget is never drawn');none.dispose();}

// disposing a set leaves the pieces' own geometry for the next set
let gone=0;for(const piece of made)for(const part of piece.parts)part.geometry.addEventListener('dispose',()=>gone++);
real.dispose();drawn.dispose();
assert.equal(gone,0,'a set never disposes a piece\'s geometry');
{const again=createStaging(plan,{seed:3,models});assert.equal(again.stats.pieces>=8,true);again.dispose();}
console.log(`PASS furniture pieces: ${pieceMeshes.length} instanced meshes stand in for drawn shapes, in place, in their boxes, colliders unchanged`);

// ------------------------------------------------------------- the files ----
const root=new URL('../../',import.meta.url).pathname;
const manifest=JSON.parse(fs.readFileSync(root+'public'+FURNITURE_MANIFEST,'utf8'));
assert.deepEqual(manifest.pieces.map(p=>p.name).sort(),Object.keys(SIZES).sort(),'every piece the page asks for is listed, and nothing else');
for(const row of manifest.pieces){
  assert.match(row.path,/^assets\/furniture\/[a-z_]+\.glb$/);
  if(row.source.site==='ACS'){assert.equal(row.source.license,'ACS-own');assert.match(row.source.made,/^\d{4}-\d\d-\d\d$/);}
  else{assert.equal(row.source.license,'CC0-1.0');assert.match(row.source.url,/^https:\/\/polyhaven\.com\/a\/[a-z0-9_]+$/);}
  assert.equal(fs.statSync(root+'public/'+row.path).size,row.bytes);
}
execFileSync('python3',[root+'tools/build_furniture_models.py','--check'],{stdio:'pipe'});
console.log(`PASS furniture files: ${manifest.pieces.length} pieces, ${manifest.pieces.reduce((n,p)=>n+p.bytes,0)} bytes, listed and checked`);

// the loader: what the manifest lists and the fetch returns; nothing on a refused manifest
forgetFurniture();
{const none=await loadFurniture(['armchair'],{fetcher:async()=>({ok:false,status:404})});assert.equal(none.size,0,'no manifest, no pieces (and no throw)');}
forgetFurniture();
{const none=await loadFurniture(['armchair'],{fetcher:async()=>{throw new Error('offline');}});assert.equal(none.size,0,'offline: no pieces (and no throw)');}
console.log('PASS furniture loader: a missing manifest or no network leaves the drawn set');

// ------------------------------------------------------------- the budget ----
// The real triangle counts (the manifest's) and the example apartment building's numbers of each
// kind (1,010 items over three storeys): a desktop takes every kind but the tall plants; a phone
// (lighter detail) the living rooms' armchairs and coffee tables only.
const TRI=Object.fromEntries(manifest.pieces.map(p=>[p.name,p.triangles]));
const block=(counts)=>({rooms:[{room:{id:'r',level:0},items:Object.entries(counts).flatMap(([name,n])=>Array.from({length:n},()=>({
  armchair:{kind:'armchair',w:.84,d:.84},dining_chair:{kind:'chair',w:.46,d:.5},coffee_long:{kind:'coffee',w:1.15,d:.6},
  coffee_round:{kind:'coffee',w:.8,d:.7},side_table:{kind:'nightstand',w:.5,d:.42},pendant:{kind:'pendant',w:1.2,d:.4},
  plant_tall:{kind:'plant',w:.5,d:.5,h:1.5},plant_small:{kind:'plant',w:.3,d:.3,h:.5},sofa:{kind:'sofa',w:2.2,d:.94},bed:{kind:'bed',w:1.8,d:2.1},wc:{kind:'wc',w:.78,d:.7}}[name])))}]});
const EXAMPLE={plant_tall:33,dining_chair:36,pendant:6,coffee_long:7,armchair:16,side_table:30};
const spent=(names,counts)=>[...names].reduce((n,name)=>n+counts[name]*TRI[name]*(name==='pendant'?pendantGlobes({w:1.2}):1),0);
{const full=piecesFor(block(EXAMPLE),TRI,1),light=piecesFor(block(EXAMPLE),TRI,.5);
 assert.deepEqual([...full],['armchair','coffee_long','pendant','side_table','dining_chair'],`desktop: ${[...full]}`);
 assert.deepEqual([...light],['armchair','coffee_long'],`phone: ${[...light]}`);
 // with its sofas and beds: the beds take the dining chairs' place, a phone keeps its living rooms
 const HOMES={...EXAMPLE,sofa:8,bed:16,wc:18};
 assert.deepEqual([...piecesFor(block(HOMES),TRI,1)],['sofa','armchair','coffee_long','pendant','bed','side_table'],`desktop, whole homes: ${[...piecesFor(block(HOMES),TRI,1)]}`);
 assert.deepEqual([...piecesFor(block(HOMES),TRI,.5)].slice(0,3),['sofa','armchair','coffee_long'],'phone, whole homes');
 assert.ok(spent(full,EXAMPLE)<=PIECE_TRIANGLES.full&&spent(light,EXAMPLE)<=PIECE_TRIANGLES.light,'within the budget');
 const villa={armchair:4,dining_chair:8,coffee_long:1,coffee_round:1,side_table:8,pendant:1,plant_tall:6,plant_small:4};
 assert.deepEqual([...piecesFor(block(villa),TRI,1)].sort(),Object.keys(villa).sort(),'a villa takes every kind on a desktop');
 assert.ok(piecesFor(block(villa),TRI,.5).size>=5,'and most of them on a phone');
 assert.equal(piecesFor(block(EXAMPLE),{},1).size,0,'no triangle count, no piece');}
// furnitureFor fetches only the kinds that fit: on a phone, two files for the example building
{forgetFurniture();const asked=[];
 const fetcher=async url=>{asked.push(url);if(url===FURNITURE_MANIFEST)return {ok:true,json:async()=>manifest};return {ok:false,status:404};};
 const found=await furnitureFor(block(EXAMPLE),{detail:.5,fetcher,force:true});
 assert.equal(found.size,0,'(the files are refused here)');
 assert.deepEqual(asked.filter(u=>u.endsWith('.glb')).sort(),['/assets/furniture/armchair.glb','/assets/furniture/coffee_long.glb'],`a phone fetches only what it may draw: ${asked}`);
 forgetFurniture();asked.length=0;
 await furnitureFor({rooms:[{room:{},items:[{kind:'wardrobe',w:2,d:.6}]}]},{fetcher,force:true});
 assert.equal(asked.length,0,'nothing fetched for a set with no piece to draw');
 forgetFurniture();}
console.log('PASS furniture budget: a desktop and a phone each draw, and fetch, only the kinds their budget holds');
