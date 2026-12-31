import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as THREE from 'three';
import * as photorealModule from '../../public/app/ui/photoreal.mjs';
import {ALBUM_LABEL,CAPTION,NO_POOL,VIEW_NAMES,groupRenders,money,photoCount,renderFileName,shownRenders,viewLabel} from '../../public/app/ui/photoreal.mjs';
import {designerStaging,stagedAlbumInterior} from '../../public/app/ui/approved-viewer.mjs';
import {ALBUM_VIEWS,albumCameras,attachAlbumViews,fillFrame,livingRoom,localBarriers,withLocalBarriers} from '../../public/app/ui/album-views.mjs';
import {frameBounds} from '../../public/app/render/frame-bounds.mjs';

// «ألبوم صور واقعية (6 صور)» (owner 2026-11-30): the page's own rules; «جولة فيديو»
// withdrawn (owner 2026-12-01: not suitable). acs_photoreal.py is tested in
// test_photoreal_album_video.py; the page in Chromium at 393 px in
// test_photoreal_album_video_browser.cjs.

assert.equal(ALBUM_LABEL,'ألبوم صور واقعية (6 صور)');
for(const name of ['videoLabel','videoSources','frontToPool','showVideo'])assert.equal(photorealModule[name],undefined,'no video tour in the page: '+name);
assert.deepEqual(ALBUM_VIEWS.map(([name])=>name),['front','rear','pool','aerial','living','entrance'],'the server\'s order (ALBUM_VIEWS)');
assert.deepEqual(Object.keys(VIEW_NAMES),ALBUM_VIEWS.map(([name])=>name));
for(const [name,label] of ALBUM_VIEWS)assert.equal(VIEW_NAMES[name],label,'one Arabic name per view: '+name);
assert.equal(money(.48),'0.48 دولار');assert.equal(money(.08),'0.08 دولار');assert.equal(money(0.7),'0.70 دولار');assert.equal(money('x'),'');
console.log('PASS: the album label, no video tour, the six views in the server\'s order and the prices in the page\'s digits (audit AR-07)');

// ── the six cameras ────────────────────────────────────────────────────────
const v=(x,y,z)=>new THREE.Vector3(x,y,z),box=(a,b)=>new THREE.Box3(v(...a),v(...b));
const built=box([0,0,0],[16,7,12]),front=v(0,0,1);                  // the entrance faces +z
const pool=box([4,-1.5,15],[12,0,19]);                                  // in front of the garden side (+z beyond the facade)
const rooms=[{box:box([0,0,0],[10,3.2,8]),name:'bedroom_1 غرفة نوم',level:0},{box:box([10,0,0],[16,3.2,6]),name:'majlis مجلس',level:0},
  {box:box([0,3.4,0],[16,6.6,12]),name:'living_upper',level:1}];
const door=box([7.4,0,11.9],[8.6,2.4,12.1]);
const scene={built,front,ground:0,fov:43,pools:[pool],rooms,door,obstacles:[]};
const cams=albumCameras(scene,393/400);
assert.deepEqual(cams.map(c=>c.name),['front','rear','pool','aerial','living','entrance']);
const byName=Object.fromEntries(cams.map(c=>[c.name,c]));
const look=c=>c.target.clone().sub(c.position).normalize();
// Live 2026-11-30: the front was an eye-level shot, about half sand, and nearly the
// entrance's own. It is now a three-quarter view a little raised, framed on the building.
assert.ok(byName.front.position.z>12&&byName.front.position.y>6,'the front from the entrance side, raised: '+byName.front.position.toArray());
const frontLook=look(byName.front);
assert.ok(frontLook.z<-.6&&Math.abs(frontLook.x)>.3,'three-quarters onto the facade: '+frontLook.toArray());
assert.ok(frontLook.y<-.15&&frontLook.y>-.4,'looking a little down (about 15°): '+frontLook.y);
// How much of the frame the building takes: its box's corners as the camera sees them.
const framed=(cam,aspect,box=built)=>{
  const camera=new THREE.PerspectiveCamera(cam.fov,aspect,.1,1e4);camera.position.copy(cam.position);camera.lookAt(cam.target);camera.updateMatrixWorld();
  let x0=1e9,x1=-1e9,y0=1e9,y1=-1e9;
  for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
    const p=v(x,y,z).project(camera);x0=Math.min(x0,p.x);x1=Math.max(x1,p.x);y0=Math.min(y0,p.y);y1=Math.max(y1,p.y);}
  return {wide:(x1-x0)/2,tall:(y1-y0)/2,below:(y0+1)/2,inside:x0>=-1.001&&x1<=1.001&&y0>=-1.001&&y1<=1.001};
};
for(const aspect of [393/400,351/511,1142/576,1.6]){
  const cam=albumCameras(scene,aspect)[0],f=framed(cam,aspect);
  assert.ok(f.inside,'the whole building in the front view at '+aspect.toFixed(2)+': '+JSON.stringify(f));
  assert.ok(Math.max(f.wide,f.tall)>=.9,'the building fills the front view across its tighter side at '+aspect.toFixed(2)+': '+JSON.stringify(f));
  assert.ok(f.below<=.2,'little ground under the building at '+aspect.toFixed(2)+': '+JSON.stringify(f));
}
// The eye-level front it replaces left about 40 % of the frame as ground under the building.
{const eye=v(8,1.65,6),old={...frameBounds(built,v(.12,0,1).normalize(),43,393/400,1.1,eye),fov:43};assert.ok(framed(old,393/400).below>.35,'the old front: '+JSON.stringify(framed(old,393/400)));}
// fillFrame keeps the direction it is given and fills the frame with the box.
{const fit=fillFrame(built,v(1,.3,1),43,1.5,1.06),dir=fit.position.clone().sub(fit.target).normalize();
  assert.ok(dir.distanceTo(v(1,.3,1).normalize())<1e-9,'the same direction');
  const f=framed({...fit,fov:43},1.5);assert.ok(f.inside&&Math.abs(Math.max(f.wide,f.tall)-1/1.06)<.01,JSON.stringify(f));}
assert.ok(byName.rear.position.z<0&&byName.rear.position.y>1.65,'the rear and garden from behind, a little raised');
assert.ok(byName.pool.position.z>19&&look(byName.pool).z<0&&byName.pool.label==='المسبح والفناء','beyond the pool, towards the building');
assert.ok(byName.aerial.position.y>built.max.y+5&&look(byName.aerial).y<-.5,'from above, three-quarters');
assert.ok(rooms[1].box.containsPoint(byName.living.position)&&byName.living.fov===64,'inside the majlis with a wide lens');
assert.ok(Math.abs(byName.living.position.y-1.6)<1e-6&&byName.living.lamp?.intensity>0,'at eye level, the room lamp on');
assert.ok(Math.abs(byName.entrance.position.y-1.65)<1e-6&&byName.entrance.position.z>12,'the entrance from the street at eye level');
assert.ok(byName.entrance.position.distanceTo(door.getCenter(v()))<byName.front.position.distanceTo(door.getCenter(v())),'closer on the door than the front view');
// Two different pictures: the cameras apart and aimed at different points.
const apart=(a,b,size=built.getSize(v()).length())=>{
  assert.ok(a.position.distanceTo(b.position)>.3*size,'the front and the entrance cameras are apart: '+a.position.distanceTo(b.position).toFixed(1)+' m');
  assert.ok(a.target.distanceTo(b.target)>1.5||look(a).angleTo(look(b))>THREE.MathUtils.degToRad(12),'aimed differently');
  assert.ok(look(a).angleTo(look(b))>THREE.MathUtils.degToRad(10),'looking differently: '+THREE.MathUtils.radToDeg(look(a).angleTo(look(b))).toFixed(1)+'°');
};
apart(byName.front,byName.entrance);
// Final audit FA-8: the entrance looked straight ahead from eye height at the door, which
// cut the roof of a taller building and left about half the frame ground (this test pinned
// that level look). It stands at eye height and looks up at the door's part of the facade,
// from the ground to the roof, filling the frame.
const slab=box([8-3.2*393/400,0,11.5],[8+3.2*393/400,7,12.5]);
for(const aspect of [393/400,1142/576]){
  const cam=albumCameras(scene,aspect)[5],f=framed(cam,aspect,aspect<1?slab:box([4.8,0,11.5],[11.2,7,12.5])),d=framed(cam,aspect,door);
  assert.ok(Math.abs(cam.position.y-1.65)<1e-6&&look(cam).y>.05,'from eye height, looking up at '+aspect.toFixed(2)+': '+look(cam).y.toFixed(3));
  assert.ok(f.inside,'the door\'s part of the facade, roof included, in the entrance view at '+aspect.toFixed(2)+': '+JSON.stringify(f));
  assert.ok(f.below<=.12,'little ground under it at '+aspect.toFixed(2)+': '+JSON.stringify(f));
  assert.ok(d.inside&&Math.abs(cam.target.x-8)<1e-6&&Math.abs(cam.target.z-12)<1e-6,'aimed at the door\'s part of the facade: '+cam.target.toArray());
}
// The level look it replaces: half the frame under the building was ground.
{const old={...frameBounds(slab,v(.3,0,1).normalize(),43,393/400,1.15,v(8,1.65,12)),fov:43};assert.ok(framed(old,393/400,slab).below>.3,'the old entrance: '+JSON.stringify(framed(old,393/400,slab)));}
// No door known: the gate; neither: the middle of the entrance side, closer than the front, at eye level.
{
  const gate=box([12,0,22],[15,2,22.3]);
  const viaGate=albumCameras({...scene,door:null,gate},1).find(c=>c.name==='entrance');
  assert.ok(Math.abs(viaGate.target.x-13.5)<1e-6&&Math.abs(viaGate.target.z-22.15)<1e-6&&Math.abs(viaGate.position.y-1.65)<1e-6,'the gate when no door is known');
  const none=albumCameras({...scene,door:null},1),f=none[0],e=none[5];
  apart(f,e);
  assert.ok(Math.abs(e.position.y-1.65)<1e-6&&e.target.z>=12-1e-6&&Math.abs(e.target.x-8)<1e-6,'the middle of the entrance side at eye level: '+e.target.toArray());
  assert.ok(e.position.distanceTo(e.target)<f.position.distanceTo(f.target),'closer than the front view');
}
for(const c of cams)for(const n of [...c.position.toArray(),...c.target.toArray()])assert.ok(Number.isFinite(n),c.name+' is a real camera');
// Fallbacks: no pool (the side court), no room (a designer camera inside), nothing known.
const plain=albumCameras({built,front,ground:0,fov:45,pools:[],rooms:[],door:null,inside:{position:v(3,1.6,3),direction:v(1,0,0)}},1);
assert.equal(plain.find(c=>c.name==='pool').label,'الفناء الجانبي');
assert.equal(plain.find(c=>c.name==='pool').label,NO_POOL,'the page (ui/photoreal.mjs) knows the viewer\'s word for no pool');
assert.deepEqual(plain.find(c=>c.name==='living').position.toArray(),[3,1.6,3],'the designer\'s own camera inside');
const bare=albumCameras({built,front,ground:0,pools:[],rooms:[]},1).find(c=>c.name==='living');
assert.ok(built.containsPoint(bare.position),'across the ground floor when nothing else is known');
assert.equal(livingRoom(rooms).name,'majlis مجلس','a room named for living on the lowest storey, before a larger bedroom');
assert.equal(livingRoom(rooms.filter(r=>!/majlis/.test(r.name))).name,'bedroom_1 غرفة نوم','else the largest room there');
// The album captures the living space identified in the designer's model,
// at that room's real floor height, clear of even low staged seating.
{
  const lounge={kind:'living',room:{x:1,y:.22,z:2,w:5,d:4,h:3,level:0}};
  const bedroom={kind:'bedroom',room:{...lounge.room,w:9}};
  assert.deepEqual(stagedAlbumInterior([bedroom],[]),{},'no staged lounge keeps the original camera fallback');
  const seat={floor:'F0',minX:1,minZ:2,maxX:2.4,maxZ:3.4,minY:.22,maxY:1};
  const staged=stagedAlbumInterior([bedroom,lounge],[seat]);
  const view=albumCameras({...scene,...staged},.8).find(c=>c.name==='living');
  assert.equal(staged.rooms.length,1);
  assert.ok(staged.rooms[0].box.containsPoint(view.position)&&Math.abs(view.position.y-1.82)<1e-6);
  assert.ok(view.position.x>seat.maxX+.28||view.position.z>seat.maxZ+.28,'photo taken from a place a person can stand');
  const rooms=[],model={levels:[{index:0,template:'G'}],floors:{G:{rooms:[
    {role:'living',rect:[1,2,5,4],objects:[{kind:'sofa',x:.7,z:.7,w:1.4,d:1.4,h:1}]}
  ]}}};
  const native=designerStaging(model,{floorAt:()=>.22,albumRoom:r=>rooms.push(r)});
  assert.equal(native.rooms.length,0,'a room furnished by its designer receives no preview pieces');
  const own=stagedAlbumInterior(rooms,[]);
  assert.equal(own.rooms.length,1);
  assert.equal(own.obstacles.length,1,'a real sofa still blocks the camera when preview furniture is hidden');
  const camera=albumCameras({...scene,...own},.8).find(c=>c.name==='living');
  assert.ok(camera.position.x>seat.maxX+.28||camera.position.z>seat.maxZ+.28);
  const basement={level:-1,name:'parking',box:built},hall={level:0,name:'entrance_hall مدخل',box:built};
  assert.equal(livingRoom([basement,hall,...staged.rooms]).name,'living');
}
console.log('PASS: the six views: the front three-quarters and raised, filling the frame, the entrance close from eye level on the door up to the roof (else the gate, else the entrance side), the rear, over the pool, from above, inside the majlis; fallbacks');

// ── the hook puts the owner's camera back ──────────────────────────────────
{
  const camera=new THREE.PerspectiveCamera(43,1.2,.1,1000);camera.position.set(30,12,40);camera.lookAt(5,2,5);camera.updateMatrixWorld();
  const kept={position:camera.position.toArray(),quaternion:camera.quaternion.toArray(),fov:camera.fov};
  const seen=[],steps=[];let renders=0;
  const container={acsStill:(ratio,read)=>{seen.push({ratio,position:camera.position.toArray(),fov:camera.fov});return read('canvas');}};
  attachAlbumViews(container,{camera,render:()=>{renders++;},scene:()=>scene,
    prepare:view=>{steps.push('show '+view.name);return()=>steps.push('back '+view.name);}});
  assert.deepEqual(container.acsViews.list().map(x=>x.name),['front','rear','pool','aerial','living','entrance']);
  assert.equal(container.acsViews.list()[4].label,'الصالة والمجلس');
  assert.equal(container.acsViews.still('living',2.5,canvas=>canvas==='canvas'),true,'the still is read in the same call');
  assert.equal(seen.length,1);assert.equal(seen[0].ratio,2.5);assert.equal(seen[0].fov,64,'drawn from the view, not the owner\'s camera');
  assert.ok(seen[0].position[1]<3,'inside the room');
  assert.deepEqual([camera.position.toArray(),camera.quaternion.toArray(),camera.fov],[kept.position,kept.quaternion,kept.fov],'the owner\'s camera is back exactly');
  assert.deepEqual(steps,['show living','back living']);assert.equal(renders,1,'and drawn as it was');
  assert.equal(container.acsViews.still('roof',1,()=>true),null,'only the six');
  container.acsStill=()=>true;     // another viewer took the container
  assert.equal(container.acsViews.still('front',1,()=>true),null,'a hook of a viewer that has gone draws nothing');
}
console.log('PASS: container.acsViews sets a view, draws it once and puts the camera, the visibility and the lamp back');

// The model's local camera previews reuse a lens but never enter the paid six.
{
  const camera=new THREE.PerspectiveCamera(43,1,.1,500);
  const original=camera.position.clone();
  const valid=[[-2,3,5],[24,5,4],[5,7,-8],[11,14,19]];
  const saved={site:{w:16,d:18},views:[
    ...valid.map(eye=>({camera:eye,target:[6,1,6]})),
    {camera:[1,1,1],target:[1,1,1]}, {camera:[0,0,4],target:[0,21,3]},
    {camera:[6,NaN,3],target:[6,1,2]}, {camera:[0,0,1],target:[1,2]},
    {camera:[1e24,0,0],target:[2,0,1]}]};
  const host={acsStill:(ratio,read)=>read(camera.position.toArray())};
  const local=attachAlbumViews(host,{saved,camera,scene:()=>scene,render:()=>{}});
  assert.equal(local.list().length,4);
  assert.deepEqual(local.list().map(v=>local.still(v.name,1,x=>x)),valid);
  assert.ok(camera.position.equals(original));
  assert.equal(local.still('front',1,x=>x),null);
  assert.throws(()=>local.still('saved-0',1,()=>{throw Error('read failed');}),/read failed/);
  assert.ok(camera.position.equals(original));
}

// Recorded wall dimensions, never guessed from a label or a plot-edge opening.
{
  const item={kind:'wall',h:2.2,rect:[6,11,8,.2]};
  const site={w:24,d:29,ground_level_m:0,features:[item,
    {...item,kind:'pool_fence'}, {...item,kind:'pool_door'},
    {...item,kind:'path',name:'wall'}, {...item,open:true}, {...item,h:null},
    {...item,rect:[19,4,8,.2]}, {...item,edge:'S'}, {...item,kind:'garden_light'}]};
  const rows=localBarriers(site,300);
  assert.deepEqual(rows.map(m=>m.style),['wall','screen','door']);
  assert.equal(localBarriers({...site,ground_level_m:null},300).length,0);
  const scene=new THREE.Scene();
  assert.throws(()=>withLocalBarriers(scene,rows,()=>{
    assert.equal(scene.children.length,1);
    const [wall,fence]=scene.children[0].children;
    assert.deepEqual(wall.scale.toArray(),[8,2.2,.2]);
    assert.deepEqual(wall.position.toArray(),[10,1.1,11.1]);
    assert.ok(fence.material.transparent);
    throw Error('render failed');
  }),/render failed/);
  assert.equal(scene.children.length,0);
  assert.equal(withLocalBarriers(scene,null,()=>scene.children.length),0);
}

// A roof-level view uses the stored eye on both a tall phone and a desktop.
for(const aspect of [360/820,1440/900]){
  const camera=new THREE.PerspectiveCamera(43,aspect,.1,600);
  const saved={site:{w:30,d:42},views:[{camera:[15,60,24],target:[15,0,21]}]};
  const host={acsStill:(ratio,read)=>read(camera)};
  const views=attachAlbumViews(host,{camera,saved,scene:()=>scene,render:()=>{}});
  views.still('saved-0',1,eye=>{
    assert.deepEqual(eye.position.toArray(),saved.views[0].camera);
    for(const x of [0,30])for(const z of [0,42])for(const y of [0,built.max.y]){
      const ndc=v(x,y,z).project(eye);
      assert.ok(Math.max(Math.abs(ndc.x),Math.abs(ndc.y))<1,'whole parcel in frame');
    }
  });
  assert.equal(camera.fov,43);
}

// ── the list, as the owner sees it ─────────────────────────────────────────
const item=(i,state,extra={})=>({id:'v'+i,kind:'album_item',album_id:'A1',album_index:i,view_name:ALBUM_VIEWS[i][0],state,image:state==='SUCCEEDED',lighting:'sunset',created_at:'2026-11-30T12:00:0'+i+'Z',...extra});
// A tour stored before 2026-12-01 (an older server may still list it): never shown.
const renders=[{id:'vid',kind:'video',state:'SUCCEEDED',video:true,image:false,duration_s:5},
  item(1,'SUCCEEDED'),item(0,'SUCCEEDED'),item(2,'FAILED'),item(3,'SUCCEEDED'),item(4,'SUCCEEDED'),item(5,'SUCCEEDED'),
  {id:'one',kind:'image',state:'SUCCEEDED',image:true,lighting:'day'},{id:'old',state:'SUCCEEDED',image:true,lighting:'night'},
  {id:'run',kind:'video',state:'RUNNING',image:false,duration_s:10},
  {id:'b0',kind:'album_item',album_id:'B',album_index:0,view_name:'front',state:'FAILED',image:false}];
const groups=groupRenders(renders);
assert.deepEqual(groups.map(g=>g.kind||'image'),['album','image','image','album'],'no video tour among them');
assert.deepEqual(groups[0].items.map(i=>i.album_index),[0,1,2,3,4,5],'an album\'s views in order');
assert.equal(groups[0].state,'SUCCEEDED','finished views are shown, a failed one with them');
assert.equal(groups[3].state,'FAILED','an album whose views all failed is not offered');
assert.deepEqual(shownRenders(renders).map(r=>r.id),['v1','v0','v2','v3','v4','v5','one','old','b0'],'a stored tour, finished or running, is left out');
assert.deepEqual([shownRenders(null),shownRenders([null,7,{kind:'video'}])],[[],[]]);
console.log('PASS: «صور تخيلية» groups an album\'s views and never shows a stored video tour');

// ── live 2026-11-30: the third view's name, the count, the file names ─────────
assert.equal(viewLabel('pool',true),'المسبح والفناء');assert.equal(viewLabel('pool',false),'الفناء الجانبي');
assert.equal(viewLabel('pool',null),'المسبح والفناء','an album of another version keeps the stored name');
assert.equal(viewLabel('front',false),'الواجهة الأمامية');
assert.deepEqual([0,1,2,3,5,6,10,11,12,99,100,103].map(photoCount),
  ['0 صورة','1 صورة','صورتان','3 صور','5 صور','6 صور','10 صور','11 صورة','12 صورة','99 صورة','100 صورة','103 صور']);
const P='4da55472-ee95-4870-a370-12e1e4839ac6';
const album6=ALBUM_VIEWS.map(([name],i)=>({id:'a'+i,kind:'album_item',album_id:'A',album_index:i,view_name:name,lighting:'day',created_at:'2026-11-30T21:25:4'+i+'.497128+00:00'}));
const names=album6.map(r=>renderFileName(r,P,false));
assert.deepEqual(names,['ACS-4da55472-AI-render-album-01-front-day-2026-11-30-2125.png','ACS-4da55472-AI-render-album-02-rear-day-2026-11-30-2125.png',
  'ACS-4da55472-AI-render-album-03-court-day-2026-11-30-2125.png','ACS-4da55472-AI-render-album-04-aerial-day-2026-11-30-2125.png',
  'ACS-4da55472-AI-render-album-05-living-day-2026-11-30-2125.png','ACS-4da55472-AI-render-album-06-entrance-day-2026-11-30-2125.png']);
assert.equal(new Set(names).size,6,'«تنزيل الكل»: six names, none over another');
assert.equal(renderFileName(album6[2],P,true),'ACS-4da55472-AI-render-album-03-pool-day-2026-11-30-2125.png','a pool only where the model has one');
assert.equal(renderFileName(album6[2],P,null),'ACS-4da55472-AI-render-album-03-pool-day-2026-11-30-2125.png','an older album keeps its stored view');
assert.equal(renderFileName({kind:'image',lighting:'sunset',created_at:'2026-11-30T19:31:56Z'},P),'ACS-4da55472-AI-render-image-sunset-2026-11-30-1931.png');
assert.equal(renderFileName({kind:'album_item',view_name:'<x>',album_index:9,lighting:'?'},'',null),'ACS-project-AI-render-album-10-view.png','nothing outside ASCII, whatever the row says');
for(const name of names)assert.ok(/^[A-Za-z0-9._-]+$/.test(name)&&name.includes('AI-render')&&name.endsWith('.png'),name);
const sourceText=fs.readFileSync('public/app/ui/photoreal.mjs','utf8');
assert.ok(!/صورة-تخيلية-|جولة-فيديو-تخيلية-/.test(sourceText),'no Arabic file name is left');
assert.ok(!/\.mp4|video\/mp4/.test(sourceText),'no video file is named or saved');
console.log('PASS: «الفناء الجانبي» without a pool (the slide, the alt text, the file), Arabic counts, ASCII file names unique per view with AI-render');

// ── the page's requests, its DOM under the CSP, and the download ──────────
const source=fs.readFileSync('public/app/ui/photoreal.mjs','utf8');
assert.ok(/action:'album',album_id:albumId,render_id:newId\(\),index,view:shots\[index\]\.view,lighting,view_source:source,revision_id:revisionId\|\|null,capture_base64:capture/.test(source),'one view per request, the album\'s id on each');
assert.ok(/for\(const view of views\)shots\.push\(\{view:view\.name,shot:await captureStill\(host,LONG_SIDE,view\.name\)\}\)/.test(source),'all six drawn before anything is sent');
assert.ok(!/action:'video'/.test(source),'the page never asks for a video tour');
assert.ok(source.includes("action:'album_status',album_id:albumId"),'the album followed as one');
for(const blocked of [/\.style\s*\.\s*cssText\s*=/,/setAttribute\(\s*['"]style['"]/,/style\s*=\s*"/,/innerHTML/])
  assert.ok(!blocked.test(source),'no inline style or HTML under the page CSP: '+blocked);
assert.equal((source.match(/el\('figcaption',CAPTION,figure,'pr-caption'\)/g)||[]).length,2,'the caption on the image and on every album slide');
assert.ok(source.includes("'تنزيل الكل'")&&source.includes("'تنزيل هذه الصورة'")&&!source.includes("'تنزيل الفيديو'"));
assert.ok(!/el\('video'|<video|createElement\('video'/.test(source),'no video player');
assert.ok(source.includes("'التكلفة التقريبية: نحو '+money(prices.album)+' (6 × '+money(prices.image)+').'"),'the album\'s cost before it starts');
assert.ok(!/فيديو|جولة|لجولة|prDuration|prSource|pr-pair|من الواجهة إلى المسبح/.test(source),'no tour wording, durations, start images or end frame');
// Live bug 2026-11-30: the bitmap was closed before its height was read.
const captioned=source.slice(source.indexOf('export async function captioned('),source.indexOf('// Inside the open dialog'));
assert.ok(/const bitmap=await createImageBitmap\(blob\),width=bitmap\.width,height=bitmap\.height;/.test(captioned),'the size is read first');
assert.ok(captioned.indexOf('bitmap.close')>captioned.indexOf('ctx.fillText(CAPTION'),'the bitmap is closed after the band is drawn');
assert.ok(/ctx\.fillRect\(0,height,width,band\)/.test(captioned)&&!/bitmap\.height/.test(captioned.slice(captioned.indexOf('canvas.height='))),'the band under the image');
assert.equal(CAPTION,'صورة تخيلية للعرض — المرجع هو المخططات والمجسّم');
console.log('PASS: the requests, the CSP-safe DOM, the caption on every image, the album\'s cost, no video tour, and the band under the image');

// ── the viewers, the CSP and the privacy page ──────────────────────────────
const viewer=fs.readFileSync('public/app/ui/approved-viewer.mjs','utf8');
assert.equal((viewer.match(/attachAlbumViews\(container,\{camera,render,scene:/g)||[]).length,2,'both viewers set the six views');
assert.ok(viewer.includes("import {attachAlbumViews} from './album-views.mjs';"));
const netlify=fs.readFileSync('netlify.toml','utf8');
assert.ok(/media-src 'self';/.test(netlify)&&!/media-src[^;"]*blob:/.test(netlify),'no media plays from memory: media-src \'self\' as before the tour');
const css=fs.readFileSync('public/app/styles/connected-workspace.css','utf8');
assert.ok(/\.pr-strip\{[^}]*scroll-snap-type:x mandatory/.test(css)&&/\.pr-slide\{[^}]*scroll-snap-align:center/.test(css),'one image at a time');
assert.ok(!/\.pr-video|\.pr-choice|فيديو/.test(css),'no player or tour choices styled');
const privacy=fs.readFileSync('public/privacy.html','utf8');
assert.ok(privacy.includes('«ألبوم صور واقعية»')&&privacy.includes('“photoreal album”')&&privacy.includes('AI-render'),'the privacy page names the album and the AI-render file names');
assert.ok(!/فيديو|جولة|video|Kling/i.test(privacy),'and no video tour: the page says what the site does');
console.log('PASS: both viewers expose the album views; media-src \'self\' only; the gallery snaps; the privacy page names no video');
