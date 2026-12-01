import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as THREE from 'three';
import {ALBUM_LABEL,CAPTION,NO_POOL,VIEW_NAMES,frontToPool,groupRenders,money,photoCount,renderFileName,videoLabel,videoSources,viewLabel} from '../../public/app/ui/photoreal.mjs';
import {ALBUM_VIEWS,albumCameras,attachAlbumViews,fillFrame,livingRoom} from '../../public/app/ui/album-views.mjs';
import {frameBounds} from '../../public/app/render/frame-bounds.mjs';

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
assert.ok(Math.abs(look(byName.entrance).y)<.08,'the entrance looks straight ahead, at eye level');
assert.ok(byName.entrance.target.distanceTo(door.getCenter(v()).setY(1.65))<1e-6,'aimed at the door');
// No door known: the gate; neither: the middle of the entrance side, closer than the front, at eye level.
{
  const gate=box([12,0,22],[15,2,22.3]);
  const viaGate=albumCameras({...scene,door:null,gate},1).find(c=>c.name==='entrance');
  assert.ok(viaGate.target.distanceTo(gate.getCenter(v()).setY(1.65))<1e-6&&Math.abs(viaGate.position.y-1.65)<1e-6,'the gate when no door is known');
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
console.log('PASS: the six views: the front three-quarters and raised, filling the frame, the entrance close at eye level on the door (else the gate, else the entrance side), the rear, over the pool, from above, inside the majlis; fallbacks');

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

// ── live 2026-11-30: the third view's name, the count, the file names ─────────
assert.equal(viewLabel('pool',true),'المسبح والفناء');assert.equal(viewLabel('pool',false),'الفناء الجانبي');
assert.equal(viewLabel('pool',null),'المسبح والفناء','an album of another version keeps the stored name');
assert.equal(viewLabel('front',false),'الواجهة الأمامية');
assert.deepEqual([0,1,2,3,5,6,10,11,12,99,100,103].map(photoCount),
  ['٠ صورة','١ صورة','صورتان','٣ صور','٥ صور','٦ صور','١٠ صور','١١ صورة','١٢ صورة','٩٩ صورة','١٠٠ صورة','١٠٣ صور']);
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
assert.equal(renderFileName({kind:'video',duration_s:10,lighting:'day',created_at:'2026-11-30T21:29:00Z'},P),'ACS-4da55472-AI-render-video-10s-2026-11-30-2129.mp4','a video says AI-render: it has no caption band');
assert.equal(renderFileName({kind:'album_item',view_name:'<x>',album_index:9,lighting:'?'},'',null),'ACS-project-AI-render-album-10-view.png','nothing outside ASCII, whatever the row says');
for(const name of [...names,renderFileName({kind:'video'},P)])assert.ok(/^[A-Za-z0-9._-]+$/.test(name)&&name.includes('AI-render'),name);
const sourceText=fs.readFileSync('public/app/ui/photoreal.mjs','utf8');
assert.ok(!/صورة-تخيلية-|جولة-فيديو-تخيلية-/.test(sourceText),'no Arabic file name is left');
assert.ok(sourceText.includes("'من الواجهة إلى الفناء الجانبي (تبدأ من صورة الواجهة وتنتهي بصورة الفناء الجانبي من الألبوم)'")&&sourceText.includes('pairPool===false?'),'no pool: the side court\'s words');
console.log('PASS: «الفناء الجانبي» without a pool (the slide, the alt text, the video list, the file), Arabic counts, ASCII file names unique per view with AI-render');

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
assert.ok(privacy.includes('أما الفيديو فلا يحمل هذا الشريط')&&privacy.includes('videos\n     carry no caption band')&&privacy.includes('AI-render'),'and that a video carries no caption band, its file named as an AI render');
console.log('PASS: both viewers expose the album views; media-src blob: only; the gallery snaps; the privacy page names the videos');
