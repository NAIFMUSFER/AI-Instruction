import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as THREE from 'three';
import {ALBUM_LABEL,CAPTION,VIEW_NAMES,frontToPool,groupRenders,money,videoLabel,videoSources} from '../../public/app/ui/photoreal.mjs';
import {ALBUM_VIEWS,albumCameras,attachAlbumViews,livingRoom} from '../../public/app/ui/album-views.mjs';

// «ألبوم صور واقعية (6 صور)» and «جولة فيديو (5 ثوانٍ)» (owner 2026-11-30): the page's
// own rules. acs_photoreal.py is tested in test_photoreal_album_video.py; the page
// in Chromium at 393 px in test_photoreal_album_video_browser.cjs.

assert.equal(ALBUM_LABEL,'ألبوم صور واقعية (6 صور)');
assert.equal(videoLabel(5),'جولة فيديو (5 ثوانٍ)');assert.equal(videoLabel(10),'جولة فيديو (10 ثوانٍ)');
assert.deepEqual(ALBUM_VIEWS.map(([name])=>name),['front','rear','pool','aerial','living','entrance'],'the server\'s order (ALBUM_VIEWS)');
assert.deepEqual(Object.keys(VIEW_NAMES),ALBUM_VIEWS.map(([name])=>name));
for(const [name,label] of ALBUM_VIEWS)assert.equal(VIEW_NAMES[name],label,'one Arabic name per view: '+name);
assert.equal(money(.48),'٠٫٤٨ دولار');assert.equal(money(.35),'٠٫٣٥ دولار');assert.equal(money(0.7),'٠٫٧٠ دولار');assert.equal(money('x'),'');
console.log('PASS: the button labels, the six views in the server\'s order and the prices in Arabic digits');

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
assert.ok(Math.abs(byName.front.position.y-1.65)<1e-6&&byName.front.position.z>12,'the front at eye level, on the entrance side');
assert.ok(look(byName.front).z<-.9,'looking at the facade');
assert.ok(byName.rear.position.z<0&&byName.rear.position.y>1.65,'the rear and garden from behind, a little raised');
assert.ok(byName.pool.position.z>19&&look(byName.pool).z<0&&byName.pool.label==='المسبح والفناء','beyond the pool, towards the building');
assert.ok(byName.aerial.position.y>built.max.y+5&&look(byName.aerial).y<-.5,'from above, three-quarters');
assert.ok(rooms[1].box.containsPoint(byName.living.position)&&byName.living.fov===64,'inside the majlis with a wide lens');
assert.ok(Math.abs(byName.living.position.y-1.6)<1e-6&&byName.living.lamp?.intensity>0,'at eye level, the room lamp on');
assert.ok(Math.abs(byName.entrance.position.y-1.65)<1e-6&&byName.entrance.position.z>12,'the entrance from the street at eye level');
assert.ok(byName.entrance.position.distanceTo(door.getCenter(v()))<byName.front.position.distanceTo(door.getCenter(v())),'closer on the door than the front view');
for(const c of cams)for(const n of [...c.position.toArray(),...c.target.toArray()])assert.ok(Number.isFinite(n),c.name+' is a real camera');
// Fallbacks: no pool (the side court), no room (a designer camera inside), nothing known.
const plain=albumCameras({built,front,ground:0,fov:45,pools:[],rooms:[],door:null,inside:{position:v(3,1.6,3),direction:v(1,0,0)}},1);
assert.equal(plain.find(c=>c.name==='pool').label,'الفناء الجانبي');
assert.deepEqual(plain.find(c=>c.name==='living').position.toArray(),[3,1.6,3],'the designer\'s own camera inside');
const bare=albumCameras({built,front,ground:0,pools:[],rooms:[]},1).find(c=>c.name==='living');
assert.ok(built.containsPoint(bare.position),'across the ground floor when nothing else is known');
assert.equal(livingRoom(rooms).name,'majlis مجلس','a room named for living on the lowest storey, before a larger bedroom');
assert.equal(livingRoom(rooms.filter(r=>!/majlis/.test(r.name))).name,'bedroom_1 غرفة نوم','else the largest room there');
console.log('PASS: the six views: the front and the entrance at eye level, the rear, over the pool, from above, inside the majlis; fallbacks');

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

// ── the list, as the owner sees it ─────────────────────────────────────────
const item=(i,state,extra={})=>({id:'v'+i,kind:'album_item',album_id:'A1',album_index:i,view_name:ALBUM_VIEWS[i][0],state,image:state==='SUCCEEDED',lighting:'sunset',created_at:'2026-11-30T12:00:0'+i+'Z',...extra});
const renders=[{id:'vid',kind:'video',state:'SUCCEEDED',video:true,image:false,duration_s:5},
  item(1,'SUCCEEDED'),item(0,'SUCCEEDED'),item(2,'FAILED'),item(3,'SUCCEEDED'),item(4,'SUCCEEDED'),item(5,'SUCCEEDED'),
  {id:'one',kind:'image',state:'SUCCEEDED',image:true,lighting:'day'},{id:'old',state:'SUCCEEDED',image:true,lighting:'night'},
  {id:'b0',kind:'album_item',album_id:'B',album_index:0,view_name:'front',state:'FAILED',image:false}];
const groups=groupRenders(renders);
assert.deepEqual(groups.map(g=>g.kind||'image'),['video','album','image','image','album']);
assert.deepEqual(groups[1].items.map(i=>i.album_index),[0,1,2,3,4,5],'an album\'s views in order');
assert.equal(groups[1].state,'SUCCEEDED','finished views are shown, a failed one with them');
assert.equal(groups[4].state,'FAILED','an album whose views all failed is not offered');
assert.deepEqual(videoSources(renders).map(r=>r.id),['v0','v1','v3','v4','v5','one','old'],'finished stills only (no video, no failed view), an album\'s in its order');
assert.deepEqual(frontToPool(renders),null,'its pool view failed: no «من الواجهة إلى المسبح»');
const pair=frontToPool(renders.map(r=>r.id==='v2'?{...r,state:'SUCCEEDED',image:true}:r));
assert.deepEqual([pair.start.id,pair.end.id],['v0','v2']);
console.log('PASS: «صور تخيلية» groups an album\'s views; a video starts from a finished still; «من الواجهة إلى المسبح» needs both');

// ── the page's requests, its DOM under the CSP, and the download ──────────
const source=fs.readFileSync('public/app/ui/photoreal.mjs','utf8');
assert.ok(/action:'album',album_id:albumId,render_id:newId\(\),index,view:shots\[index\]\.view,lighting,view_source:source,revision_id:revisionId\|\|null,capture_base64:capture/.test(source),'one view per request, the album\'s id on each');
assert.ok(/for\(const view of views\)shots\.push\(\{view:view\.name,shot:await captureStill\(host,LONG_SIDE,view\.name\)\}\)/.test(source),'all six drawn before anything is sent');
assert.ok(/action:'video',render_id:newId\(\),source_render_id:sourceId,duration:choice\.duration/.test(source)&&/body\.end_render_id=choice\.end/.test(source));
assert.ok(source.includes("action:'album_status',album_id:albumId"),'the album followed as one');
for(const blocked of [/\.style\s*\.\s*cssText\s*=/,/setAttribute\(\s*['"]style['"]/,/style\s*=\s*"/,/innerHTML/])
  assert.ok(!blocked.test(source),'no inline style or HTML under the page CSP: '+blocked);
assert.equal((source.match(/el\('figcaption',CAPTION,figure,'pr-caption'\)/g)||[]).length,3,'the caption on the image, on every album slide and on the video');
assert.ok(source.includes("'تنزيل الكل'")&&source.includes("'تنزيل هذه الصورة'")&&source.includes("'تنزيل الفيديو'"));
assert.ok(/video\.muted=true;video\.defaultMuted=true;video\.playsInline=true;video\.controls=true/.test(source)&&source.includes("video.setAttribute('playsinline','')"),'muted, inline, with controls');
assert.ok(source.includes("'التكلفة التقريبية: نحو '+money(prices.album)+' (٦ × '+money(prices.image)+').'"),'the album\'s cost before it starts');
assert.ok(source.includes("'التكلفة التقريبية: نحو '+money(clip)+' لجولة '"),'the video\'s cost before it starts');
assert.ok(source.includes('فنُعدّ أولًا صورة من العرض الحالي'),'without a still, the page says it makes one first, with its cost');
assert.ok(source.includes("من الواجهة إلى المسبح"));
// Live bug 2026-11-30: the bitmap was closed before its height was read.
const captioned=source.slice(source.indexOf('export async function captioned('),source.indexOf('// Inside the open dialog'));
assert.ok(/const bitmap=await createImageBitmap\(blob\),width=bitmap\.width,height=bitmap\.height;/.test(captioned),'the size is read first');
assert.ok(captioned.indexOf('bitmap.close')>captioned.indexOf('ctx.fillText(CAPTION'),'the bitmap is closed after the band is drawn');
assert.ok(/ctx\.fillRect\(0,height,width,band\)/.test(captioned)&&!/bitmap\.height/.test(captioned.slice(captioned.indexOf('canvas.height='))),'the band under the image');
assert.equal(CAPTION,'صورة تخيلية للعرض — المرجع هو المخططات والمجسّم');
console.log('PASS: the requests, the CSP-safe DOM, the caption on every image and the video, the costs, and the band under the image');

// ── the viewers, the CSP and the privacy page ──────────────────────────────
const viewer=fs.readFileSync('public/app/ui/approved-viewer.mjs','utf8');
assert.equal((viewer.match(/attachAlbumViews\(container,\{camera,render,scene:/g)||[]).length,2,'both viewers set the six views');
assert.ok(viewer.includes("import {attachAlbumViews} from './album-views.mjs';"));
const netlify=fs.readFileSync('netlify.toml','utf8');
assert.ok(/media-src 'self' blob:;/.test(netlify),'the clip plays from memory (blob:) and from nowhere else');
const css=fs.readFileSync('public/app/styles/connected-workspace.css','utf8');
assert.ok(/\.pr-strip\{[^}]*scroll-snap-type:x mandatory/.test(css)&&/\.pr-slide\{[^}]*scroll-snap-align:center/.test(css),'one image at a time');
const privacy=fs.readFileSync('public/privacy.html','utf8');
assert.ok(privacy.includes('«جولة')&&privacy.includes('<strong>فيديو</strong>')&&privacy.includes('generates a short')&&privacy.includes('<strong>video</strong>'),'the privacy page says videos are made too');
console.log('PASS: both viewers expose the album views; media-src blob: only; the gallery snaps; the privacy page names the videos');
