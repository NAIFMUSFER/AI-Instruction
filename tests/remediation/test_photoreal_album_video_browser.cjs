'use strict';
// «ألبوم صور واقعية (6 صور)» and «جولة فيديو (5 ثوانٍ)» in real Three/WebGL on a phone
// (393 px), under the site's own Content-Security-Policy (netlify.toml, its
// script hash swapped for this page's import map): the approved model sets six
// views itself and puts the camera back; the cost is shown before each action;
// the six are sent as one album; the gallery is swiped (a real touch scroll
// gesture), each image downloads with its caption band at the bottom, and
// «تنزيل الكل» gives every finished one; a failed view is said in Arabic; the
// video starts from a finished still (front to pool, 10 s), plays inline muted
// from memory (media-src blob:), with the caption, and downloads; refusals are
// said in Arabic; without a still, one is made first and the page says so with
// its cost. The server is a stand-in inside the page (window.ACS_AUTH): nothing
// leaves the browser and nothing is paid. acs_photoreal.py is tested in
// test_photoreal_album_video.py.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const PROJECT='11111111-1111-4111-8111-111111111111';
const CAPTION='صورة تخيلية للعرض — المرجع هو المخططات والمجسّم';
const VIEWS=['front','rear','pool','aerial','living','entrance'];
const MP4=fs.readFileSync(path.join(__dirname,'fixtures/photoreal/tour-160x90.mp4'));
const output=fs.mkdtempSync(path.join(os.tmpdir(),'acs-photoreal-av-'));
const shots=process.env.ACS_PHOTOREAL_VISUAL_OUTPUT||process.env.ACS_VISUAL_OUTPUT?path.resolve(process.env.ACS_PHOTOREAL_VISUAL_OUTPUT||process.env.ACS_VISUAL_OUTPUT):null;
if(shots)fs.mkdirSync(shots,{recursive:true});
const shoot=async(page,name)=>{if(shots)await page.screenshot({path:path.join(shots,'photoreal-album-393-'+name+'.png'),fullPage:false});};
execFileSync(process.env.PYTHON||'python3',['tests/remediation/approved_viewer_fixtures.py',output],{cwd:ROOT,stdio:'ignore'});
const fixture=JSON.parse(fs.readFileSync(path.join(output,'fixtures.json'),'utf8')).find(f=>f.kind==='residential');

const importmap='{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}';
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/app/styles/connected-workspace.css">
<script type="importmap">${importmap}</script>
</head><body><main id="designWorkspace"><section class="cw-card cw-final" data-step-panel="4"><h2>المخطط المعتمد</h2><div id="cwViewer"></div></section></main></body></html>`;
// The deployed policy, its one script hash being this page's import map's.
const deployed=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
const POLICY=deployed.replace(/'sha256-[^']+'/,"'sha256-"+crypto.createHash('sha256').update(importmap,'utf8').digest('base64')+"'");
assert.ok(/media-src 'self' blob:;/.test(POLICY),'the deployed policy plays media from memory');

// The server as the page meets it (acs_photoreal.handle): list, start, status,
// album, album_status, video, file.
async function installServer(page,mp4){
  await page.evaluate(({project,mp4})=>{
    const fake=window.fake={calls:[],renders:[],enabled:true,remaining:5,albumsLeft:2,videosLeft:2,polls:{},refuse:{},failView:'aerial',captures:[]};
    const fail=(code,message,status)=>Object.assign(new Error(message),{code,status});
    const album=id=>{const items=fake.renders.filter(r=>r.album_id===id).sort((a,b)=>a.album_index-b.album_index);
      const states=new Set(items.map(i=>i.state));
      return {id,size:6,lighting:items[0]?.lighting,created_at:items[0]?.created_at,items:items.map(i=>({...i})),
        state:states.has('RUNNING')?'RUNNING':states.has('SUCCEEDED')?'SUCCEEDED':'FAILED'};};
    const png=async capture=>{const bytes=Uint8Array.from(atob(capture),c=>c.charCodeAt(0)),view=new DataView(bytes.buffer);
      const digest=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(b=>b.toString(16).padStart(2,'0')).join('');
      return {signature:[...bytes.slice(0,8)],width:view.getUint32(16),height:view.getUint32(20),bytes:bytes.length,digest,blob:new Blob([bytes],{type:'image/png'})};};
    let clock=0;const stamp=()=>new Date(Date.UTC(2026,10,30,12,0,clock++)).toISOString();
    window.ACS_AUTH={freshSession:async()=>({access_token:'fixture-token'}),
      acsFetchJSON:async(path,body,token,timeout)=>{
        fake.calls.push({path,action:body.action,timeout,body:{...body,capture_base64:body.capture_base64?body.capture_base64.length:undefined}});
        if(path!=='/v1/projects/'+project+'/workspace/photoreal')throw fail('ROUTE','route',404);
        const refusal=fake.refuse[body.action];
        if(body.action==='list')return {ok:true,enabled:fake.enabled,unlimited:false,per_day:5,remaining:fake.remaining,
          albums_per_day:2,albums_remaining:fake.albumsLeft,videos_per_day:2,videos_remaining:fake.videosLeft,
          prices:{image:.08,album:.48,video:{5:.35,10:.7}},album_views:['front','rear','pool','aerial','living','entrance'],
          video_durations:[5,10],video_end_frame:true,renders:fake.renders.slice().reverse()};
        if(body.action==='start'){
          if(refusal)throw fail(refusal.code,refusal.message,refusal.status);
          fake.single=await png(body.capture_base64);
          const render={id:body.render_id,kind:'image',state:'RUNNING',lighting:body.lighting,view_source:body.view_source,revision_id:body.revision_id,created_at:stamp(),image:false};
          fake.renders.push(render);fake.remaining--;return {ok:true,render};
        }
        if(body.action==='album'){
          if(refusal&&(body.index===0||refusal.every))throw fail(refusal.code,refusal.message,refusal.status);
          fake.captures[body.index]={...(await png(body.capture_base64)),view:body.view,album_id:body.album_id,lighting:body.lighting};
          fake.renders.push({id:body.render_id,kind:'album_item',album_id:body.album_id,album_index:body.index,view_name:body.view,
            state:'RUNNING',lighting:body.lighting,view_source:body.view_source,revision_id:body.revision_id,created_at:stamp(),image:false});
          if(body.index===0)fake.albumsLeft--;
          return {ok:true,album:album(body.album_id)};
        }
        if(body.action==='album_status'){
          // Two views finish per poll; one view fails, in Arabic.
          let moved=0;
          for(const r of fake.renders.filter(r=>r.album_id===body.album_id&&r.state==='RUNNING').sort((a,b)=>a.album_index-b.album_index)){
            if(moved++>=2)break;
            if(r.view_name===fake.failView)Object.assign(r,{state:'FAILED',error_code:'PHOTOREAL_REFUSED',error_message:'رفضت خدمة الصور هذه اللقطة. جرّب زاوية عرض أخرى؛ لم تُحسب من صورك اليوم.'});
            else Object.assign(r,{state:'SUCCEEDED',image:true,finished_at:stamp()});
          }
          return {ok:true,album:album(body.album_id)};
        }
        if(body.action==='video'){
          if(refusal)throw fail(refusal.code,refusal.message,refusal.status);
          fake.video=body;
          const render={id:body.render_id,kind:'video',state:'RUNNING',duration_s:body.duration,source_render_id:body.source_render_id,
            end_render_id:body.end_render_id||null,lighting:'sunset',created_at:stamp(),image:false,video:false};
          fake.renders.push(render);fake.videosLeft--;return {ok:true,render};
        }
        const render=fake.renders.find(r=>r.id===body.render_id);
        if(!render)throw fail('PHOTOREAL_NOT_FOUND','الصورة غير متاحة في هذا المشروع.',404);
        if(body.action==='status'){
          fake.polls[render.id]=(fake.polls[render.id]||0)+1;
          if(fake.polls[render.id]>=2)Object.assign(render,render.kind==='video'?{state:'SUCCEEDED',video:true}:{state:'SUCCEEDED',image:true});
          return {ok:true,render};
        }
        if(body.action==='file'){
          if(render.kind==='video')return {ok:true,media_type:'video/mp4',data_base64:mp4,render};
          const canvas=document.createElement('canvas');canvas.width=320;canvas.height=180;const ctx=canvas.getContext('2d');
          const hue=(render.album_index||0)*50;ctx.fillStyle='hsl('+hue+',45%,62%)';ctx.fillRect(0,0,320,180);   // opaque, as fal returns
          ctx.fillStyle='#c9b48f';ctx.fillRect(60,60,200,90);
          return {ok:true,media_type:'image/png',data_base64:canvas.toDataURL('image/png').split(',')[1],render};
        }
        throw fail('PLAN_COMMAND_NOT_SUPPORTED','الأمر غير مدعوم.',400);
      }};
  },{project:PROJECT,mp4:mp4.toString('base64')});
}
// The caption band in a downloaded image: at the bottom, the image above, no transparent pixel.
const bandCheck=(page,file,imageHeight)=>page.evaluate(async({data,imageHeight})=>{
  const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
  const bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
  const canvas=document.createElement('canvas');canvas.width=bitmap.width;canvas.height=bitmap.height;
  const ctx=canvas.getContext('2d');ctx.drawImage(bitmap,0,0);const pixels=ctx.getImageData(0,0,canvas.width,canvas.height).data;
  const at=(x,y)=>{const i=(y*canvas.width+x)*4;return [pixels[i],pixels[i+1],pixels[i+2],pixels[i+3]];};
  const isBand=([r,g,b,a])=>a===255&&Math.abs(r-0x14)<=3&&Math.abs(g-0x23)<=3&&Math.abs(b-0x1d)<=3;
  let transparent=0;for(let i=3;i<pixels.length;i+=4)if(pixels[i]<255)transparent++;
  const rows=[];for(let y=0;y<canvas.height;y++)rows.push(isBand(at(0,y))&&isBand(at(canvas.width-1,y)));
  return {width:canvas.width,height:canvas.height,transparent,bandAtBottom:canvas.height-imageHeight>=40&&rows.slice(imageHeight).every(Boolean),
    imageAtTop:!rows.slice(0,imageHeight).some(Boolean)};
},{data:file.toString('base64'),imageHeight});

(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader','--autoplay-policy=no-user-gesture-required']});
  const context=await browser.newContext({viewport:{width:393,height:852},deviceScaleFactor:3,isMobile:true,hasTouch:true,acceptDownloads:true});
  const serve=(page,policy)=>page.route('**/*',route=>{
    const url=new URL(route.request().url());if(url.hostname!=='photoreal.test')return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',headers:{'content-security-policy':policy},body:html});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({contentType:url.pathname.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
  });
  const page=await context.newPage(),errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await serve(page,POLICY);
  await page.goto('https://photoreal.test/');
  await page.evaluate(()=>{window.violations=[];document.addEventListener('securitypolicyviolation',e=>window.violations.push({directive:e.violatedDirective,uri:e.blockedURI}));});
  await installServer(page,MP4);

  // ── the approved model: the buttons and their costs ────────────────────
  const bytes=[...fs.readFileSync(path.join(output,fixture.gltf))];
  await page.evaluate(async({bytes,revision,receipt,project})=>{
    const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');
    const {attachPhotoreal,createRenderGallery}=await import('/app/ui/photoreal.mjs');
    const host=document.getElementById('cwViewer');
    window.dispose=await showApprovedGLTF(host,new Uint8Array(bytes),revision,{receipt,onFailure:message=>{window.failure=message;}});
    window.gallery=createRenderGallery(document.querySelector('[data-step-panel="4"]'),{projectId:()=>project});
    window.photoreal=attachPhotoreal(host,{projectId:()=>project,revisionId:revision,source:'approved',gallery:window.gallery});
  },{bytes,revision:fixture.revision,receipt:fixture.receipt,project:PROJECT});
  await page.waitForFunction(()=>window.photoreal.inspect().enabled===true);
  const bar=page.locator('#cwViewer .pr-bar');
  assert.equal(await bar.locator('.pr-album-go').textContent(),'ألبوم صور واقعية (6 صور)');
  assert.equal(await bar.locator('.pr-video-go').textContent(),'جولة فيديو (5 ثوانٍ)');
  assert.ok((await bar.locator('.pr-note').textContent()).includes('٠٫٠٨ دولار'),'the single image says its cost too');
  const fits=()=>page.evaluate(()=>({page:document.querySelector('#designWorkspace').scrollWidth<=innerWidth&&document.documentElement.scrollWidth<=innerWidth,
    controls:[...document.querySelectorAll('.pr-bar button, .pr-bar .pr-note')].every(n=>{const r=n.getBoundingClientRect();return r.left>=-1&&r.right<=innerWidth+1&&r.width>0;}),
    tappable:[...document.querySelectorAll('.pr-bar button')].every(n=>n.getBoundingClientRect().height>=44)}));
  assert.deepEqual(await fits(),{page:true,controls:true,tappable:true},'the bar with the album and video buttons fits 393 px, 44 px targets');
  await bar.scrollIntoViewIfNeeded();await shoot(page,'bar');
  const views=await page.evaluate(()=>document.getElementById('cwViewer').acsViews.list());
  assert.deepEqual(views.map(v=>v.name),VIEWS,'the approved viewer offers the six views in the server\'s order');
  console.log('PASS: «ألبوم صور واقعية (6 صور)» and «جولة فيديو (5 ثوانٍ)» beside the single image, fitting 393 px');

  // ── «ألبوم صور واقعية»: the cost first; cancel sends nothing ─────────────
  const camera=()=>page.evaluate(()=>{const s=document.getElementById('cwViewer').acsViewer.inspect();return {camera:s.camera,target:s.target,view:s.view,fov:s.fov,visible:s.visibleMeshCount};});
  await bar.locator('[data-lighting=sunset]').click();
  const placed=await camera();
  await bar.locator('.pr-album-go').click();
  const confirm=page.locator('dialog.pr-confirm[open]');await confirm.waitFor();
  const text=await confirm.textContent();
  for(const words of ['التكلفة التقريبية: نحو ٠٫٤٨ دولار (٦ × ٠٫٠٨ دولار).','متبقٍّ لك اليوم: ٢ من ٢ ألبوم.','الإضاءة: غروب',
    'الواجهة الأمامية','الجهة الخلفية والحديقة','الفناء الجانبي','منظر جوي','الصالة والمجلس','المدخل من الشارع','يعيد الكاميرا إلى حيث تركتها'])
    assert.ok(text.includes(words),words+' in: '+text);
  await shoot(page,'album-cost');
  await confirm.locator('button',{hasText:'إلغاء'}).click();
  await page.waitForFunction(()=>!document.querySelector('dialog.pr-confirm'));
  assert.equal(await page.evaluate(()=>window.fake.calls.filter(c=>c.action==='album').length),0,'cancelled: nothing is sent');
  await bar.locator('.pr-album-go').click();
  await page.locator('dialog.pr-confirm[open] button',{hasText:'ابدأ الألبوم'}).click();
  await page.waitForFunction(()=>window.fake.calls.filter(c=>c.action==='album').length===6,null,{timeout:60000});
  const sent=await page.evaluate(()=>window.fake.captures.map(c=>({view:c.view,album:c.album_id,lighting:c.lighting,width:c.width,height:c.height,signature:c.signature,digest:c.digest})));
  assert.deepEqual(sent.map(s=>s.view),VIEWS,'six views, in order');
  assert.equal(new Set(sent.map(s=>s.album)).size,1,'one album');
  assert.ok(sent.every(s=>s.lighting==='sunset'&&Math.max(s.width,s.height)===1536&&s.signature.join()==='137,80,78,71,13,10,26,10'),'PNG stills of 1536 px, sunset');
  assert.equal(new Set(sent.map(s=>s.digest)).size,6,'six different views, not one view six times');
  assert.deepEqual(await camera(),placed,'the camera, the view and what is shown are back where the owner left them');
  if(shots){                       // the six stills as sent, for review
    const pngs=await page.evaluate(async()=>Promise.all(window.fake.captures.map(async c=>{const b=new Uint8Array(await c.blob.arrayBuffer());let t='';for(const x of b)t+=String.fromCharCode(x);return btoa(t);})));
    pngs.forEach((data,i)=>fs.writeFileSync(path.join(shots,'photoreal-album-393-view-'+(i+1)+'-'+VIEWS[i]+'.png'),Buffer.from(data,'base64')));
  }
  const order=await page.evaluate(()=>window.fake.calls.filter(c=>c.action==='album').map(c=>c.body.index));
  assert.deepEqual(order,[0,1,2,3,4,5]);
  console.log('PASS: the album\'s cost before it starts (٠٫٤٨ دولار); six different 1536 px views sent as one album; the camera put back');

  // ── the gallery: swipe, captions, a failed view, downloads ──────────────
  await page.waitForSelector('dialog.pr-album[open]',{timeout:60000});
  const album=page.locator('dialog.pr-album');
  await page.waitForFunction(()=>document.querySelector('dialog.pr-album')?.acsAlbum?.loaded()===5,null,{timeout:30000});
  assert.equal(await album.locator('.pr-slide').count(),6);
  assert.deepEqual(await album.locator('.pr-slide figcaption').allTextContents(),Array(6).fill(CAPTION),'the caption on every image');
  assert.ok((await album.locator('.pr-slide[data-view=aerial]').textContent()).includes('رفضت خدمة الصور هذه اللقطة'),'the failed view says so in Arabic');
  assert.equal(await album.locator('.pr-count').textContent(),'١ / ٦');
  // Live 2026-11-30: a villa without a pool showed «المسبح والفناء»; this approved model has none.
  assert.equal(await album.locator('.pr-slide[data-view=pool] .pr-slide-name').textContent(),'الفناء الجانبي · ٣ من ٦');
  assert.equal(await album.locator('.pr-slide[data-view=pool] img').getAttribute('alt'),'صورة تخيلية واقعية للمبنى: الفناء الجانبي، غروب');
  assert.ok(!(await album.textContent()).includes('المسبح'),'no pool words for a model without a pool');
  const geometry=await album.evaluate(d=>{const strip=d.querySelector('.pr-strip'),r=d.getBoundingClientRect(),s=strip.getBoundingClientRect(),slide=d.querySelector('.pr-slide').getBoundingClientRect();
    return {dialog:r.left>=0&&r.right<=innerWidth,strip:strip.scrollWidth>strip.clientWidth*5,slide:Math.abs(slide.width-s.width)<1.5,
      buttons:[...d.querySelectorAll('button')].filter(b=>b.getBoundingClientRect().width>0).every(b=>b.getBoundingClientRect().height>=44)};});
  assert.deepEqual(geometry,{dialog:true,strip:true,slide:true,buttons:true},'one image at a time, fitting the phone, 44 px buttons');
  await shoot(page,'album-1');
  // A real touch swipe on the strip: a finger drawn from left to right (right to
  // left reading: the next image comes in from the left), through Chromium's input.
  const cdp=await context.newCDPSession(page);
  const swipe=async(from,to)=>{const box=await album.locator('.pr-strip').boundingBox(),y=Math.round(box.y+box.height/2);
    const x0=Math.round(box.x+box.width*from),x1=Math.round(box.x+box.width*to);
    await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:x0,y}]});
    for(let k=1;k<=12;k++){await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:Math.round(x0+(x1-x0)*k/12),y}]});await new Promise(r=>setTimeout(r,16));}
    await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});};
  await swipe(.18,.9);
  await page.waitForFunction(()=>document.querySelector('dialog.pr-album .pr-count').textContent==='٢ / ٦',null,{timeout:5000});
  assert.equal(await album.evaluate(d=>d.acsAlbum.current()),1,'a swipe shows the next view');
  await shoot(page,'album-2-swiped');
  await album.locator('.pr-next').click();
  await page.waitForFunction(()=>document.querySelector('dialog.pr-album .pr-count').textContent==='٣ / ٦');
  await album.locator('.pr-prev').click();
  await page.waitForFunction(()=>document.querySelector('dialog.pr-album .pr-count').textContent==='٢ / ٦');
  const [one]=await Promise.all([page.waitForEvent('download'),album.locator('.pr-slide[data-view=rear] .pr-save').click()]);
  // Live 2026-11-30: the Arabic name came out as «download»; ASCII, with AI-render, one per view.
  assert.equal(one.suggestedFilename(),'ACS-11111111-AI-render-album-02-rear-sunset-2026-11-30-1200.png');
  const oneFile=fs.readFileSync(await one.path());
  const band=await bandCheck(page,oneFile,180);
  assert.deepEqual([band.width,band.height,band.transparent,band.bandAtBottom,band.imageAtTop],[320,220,0,true,true],
    'an album image downloads with its caption band at the bottom, no transparent rows: '+JSON.stringify(band));
  const files=[];page.on('download',d=>files.push(d));
  await album.locator('.pr-save-all').click();
  await page.waitForFunction(()=>!document.querySelector('dialog.pr-album .pr-save-all').disabled,null,{timeout:20000});
  await new Promise(r=>setTimeout(r,500));
  const saved=files.map(d=>d.suggestedFilename());
  assert.deepEqual(saved.map(n=>/^ACS-11111111-AI-render-album-0\d-([a-z]+)-sunset-2026-11-30-1200\.png$/.exec(n)?.[1]).sort(),['court','entrance','front','living','rear'],'«تنزيل الكل»: every finished view: '+saved);
  assert.equal(new Set(saved).size,5,'«تنزيل الكل»: one name per file, none over another');
  for(const d of files){const b=await bandCheck(page,fs.readFileSync(await d.path()),180);assert.ok(b.bandAtBottom&&b.imageAtTop&&b.transparent===0,d.suggestedFilename()+': '+JSON.stringify(b));}
  await album.locator('.cw-actions button',{hasText:'إغلاق'}).click();
  await page.waitForFunction(()=>!document.querySelector('dialog.pr-album'));
  const note=await bar.locator('.pr-note').textContent();
  assert.ok(note.includes('اكتمل الألبوم بـ٥ من ٦ صور'),note);
  await page.waitForFunction(()=>[...document.querySelectorAll('#cwRenders .pr-list button')].some(b=>b.dataset.album));
  const listed=await page.locator('#cwRenders .pr-list button[data-album]').textContent();
  assert.ok(listed.startsWith('ألبوم صور واقعية · غروب')&&listed.endsWith('(٥ صور)'),listed);
  console.log('PASS: the gallery swipes one image at a time, each with «'+CAPTION+'»; each and «تنزيل الكل» download with the band at the bottom; a failed view is said in Arabic');

  // ── «جولة فيديو»: from the front to the pool, 10 s, played inline ───────
  await bar.locator('.pr-video-go').click();
  const ask=page.locator('dialog.pr-confirm[open]');await ask.waitFor();
  assert.equal(await ask.locator('.pr-cost').textContent(),'التكلفة التقريبية: نحو ٠٫٣٥ دولار لجولة ٥ ثوانٍ.');
  assert.deepEqual(await ask.locator('[name=prDuration] + span').allTextContents(),['٥ ثوانٍ — نحو ٠٫٣٥ دولار','١٠ ثوانٍ — نحو ٠٫٧٠ دولار']);
  const stills=await ask.locator('[name=prSource] + span').allTextContents();
  assert.deepEqual(stills,['ألبوم · الواجهة الأمامية · غروب','ألبوم · الجهة الخلفية والحديقة · غروب','ألبوم · الفناء الجانبي · غروب','ألبوم · الصالة والمجلس · غروب','ألبوم · المدخل من الشارع · غروب'],'finished stills only, the side court named as such');
  assert.equal(await ask.locator('.pr-pair span').textContent(),'من الواجهة إلى الفناء الجانبي (تبدأ من صورة الواجهة وتنتهي بصورة الفناء الجانبي من الألبوم)','no pool: no pool words');
  assert.ok((await ask.textContent()).includes('متبقٍّ لك اليوم: ٢ من ٢ جولة.'));
  await ask.locator('[name=prDuration][value="10"]').check();
  assert.equal(await ask.locator('.pr-cost').textContent(),'التكلفة التقريبية: نحو ٠٫٧٠ دولار لجولة ١٠ ثوانٍ.');
  await ask.locator('.pr-pair input').check();
  assert.equal(await ask.locator('[name=prSource]').first().isDisabled(),true,'from the front to the pool: the album chooses both');
  await shoot(page,'video-cost');
  const before=await camera();
  await ask.locator('button',{hasText:'ابدأ الجولة'}).click();
  await page.waitForSelector('dialog.pr-video-dialog[open]',{timeout:30000});
  const asked=await page.evaluate(()=>window.fake.video);
  const ids=await page.evaluate(()=>Object.fromEntries(window.fake.renders.filter(r=>r.kind==='album_item').map(r=>[r.view_name,r.id])));
  assert.deepEqual([asked.source_render_id,asked.end_render_id,asked.duration],[ids.front,ids.pool,10]);
  const clip=page.locator('dialog.pr-video-dialog');
  const state=await clip.locator('video').evaluate(v=>({muted:v.muted,inline:v.playsInline,attr:v.hasAttribute('playsinline'),controls:v.controls,blob:v.src.startsWith('blob:'),
    h264:v.canPlayType('video/mp4; codecs="avc1.42E01E"')}));
  assert.deepEqual([state.muted,state.inline,state.attr,state.controls,state.blob],[true,true,true,true,true],'muted, inline, with controls, from memory');
  assert.equal(await clip.locator('figcaption').textContent(),CAPTION);
  if(state.h264){
    const played=await clip.locator('video').evaluate(v=>new Promise(resolve=>{if(v.readyState>=1)return resolve({width:v.videoWidth,error:v.error?.code||null});
      v.addEventListener('loadedmetadata',()=>resolve({width:v.videoWidth,error:null}),{once:true});v.addEventListener('error',()=>resolve({width:0,error:v.error?.code}),{once:true});setTimeout(()=>resolve({width:-1,error:'timeout'}),8000);}));
    assert.deepEqual(played,{width:160,error:null},'the MP4 plays in the page under the deployed CSP');
  }else console.log('  (this Chromium has no H.264 decoder: the clip\'s attributes and the CSP are checked, its frames are not)');
  assert.deepEqual(await page.evaluate(()=>window.violations.filter(v=>/media/.test(v.directive))),[],'no media-src violation: blob: is allowed');
  await shoot(page,'video');
  const [video]=await Promise.all([page.waitForEvent('download'),clip.locator('button',{hasText:'تنزيل الفيديو'}).click()]);
  assert.ok(/^ACS-11111111-AI-render-video-10s-2026-11-30-12\d\d\.mp4$/.test(video.suggestedFilename()),video.suggestedFilename());
  assert.ok((await clip.locator('.pr-note').textContent()).includes('بلا شريط «صورة تخيلية»'),'the note says the clip has no caption band');
  assert.ok(fs.readFileSync(await video.path()).equals(MP4),'the MP4 as stored');
  await clip.locator('button',{hasText:'إغلاق'}).click();
  await page.waitForFunction(()=>!document.querySelector('dialog.pr-video-dialog'));
  assert.deepEqual(await camera(),before,'a video moves nothing in the 3D view');
  await page.waitForFunction(()=>!!document.querySelector('#cwRenders .pr-list button[data-video]'));
  assert.ok((await page.locator('#cwRenders .pr-list button[data-video]').textContent()).startsWith('جولة فيديو · ١٠ ثوانٍ'));
  console.log('PASS: the video from the front to the side court (no pool here; 10 s, ٠٫٧٠ دولار shown first) plays inline, muted, with the caption, under media-src blob:, and downloads');

  // ── refusals, in Arabic ────────────────────────────────────────────────
  await page.evaluate(()=>{window.fake.refuse.video={code:'PHOTOREAL_VIDEO_DAILY_LIMIT',status:409,message:'لكل حساب جولتا فيديو يوميًا. يمكنك طلب جولة جديدة بعد ٢٤ ساعة من أقدم جولاتك اليوم.'};});
  await bar.locator('.pr-video-go').click();
  await page.locator('dialog.pr-confirm[open] button',{hasText:'ابدأ الجولة'}).click();
  await page.waitForFunction(()=>document.querySelector('.pr-bar .pr-note').classList.contains('bad'));
  assert.ok((await bar.locator('.pr-note').textContent()).startsWith('لكل حساب جولتا فيديو يوميًا'));
  assert.equal(await bar.locator('.pr-video-go').isDisabled(),true,'no third video today');
  await page.evaluate(()=>{window.fake.refuse.album={code:'PHOTOREAL_DAILY_CAP_REACHED',status:409,message:'اكتملت الصور الواقعية المتاحة اليوم في المنصة. حاول غدًا؛ مجسّمك ومخططاتك كما هي.'};});
  await bar.locator('.pr-album-go').click();
  await page.locator('dialog.pr-confirm[open] button',{hasText:'ابدأ الألبوم'}).click();
  await page.waitForFunction(()=>document.querySelector('.pr-bar .pr-note').textContent.startsWith('اكتملت الصور الواقعية المتاحة اليوم'));
  assert.equal(await page.evaluate(()=>window.fake.calls.filter(c=>c.action==='album').length),7,'refused at the first view: nothing more is sent');
  await page.evaluate(()=>{window.fake.refuse.album={code:'PHOTOREAL_PROVIDER_BUSY',status:503,message:'Upstream 503 Traceback'};});
  await bar.locator('.pr-album-go').click();
  await page.locator('dialog.pr-confirm[open] button',{hasText:'ابدأ الألبوم'}).click();
  await page.waitForFunction(()=>/^تعذّر إعداد الصورة الواقعية/.test(document.querySelector('.pr-bar .pr-note').textContent));
  assert.deepEqual(await camera(),before,'a refused album leaves the camera where it was');
  assert.deepEqual(await fits(),{page:true,controls:true,tappable:true});
  await page.evaluate(()=>window.dispose());
  console.log('PASS: a video or album refusal shows the server\'s Arabic message (or a plain Arabic one), the camera stays');

  // ── the designer's model, no still yet: one is made first ──────────────
  await page.evaluate(async({project})=>{
    Object.assign(window.fake,{renders:[],refuse:{},remaining:5,albumsLeft:2,videosLeft:2,video:null});
    const THREE=await import('three');const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
    const scene=new THREE.Scene(),stone=new THREE.MeshStandardMaterial({color:0xd8cdb8}),water=new THREE.MeshStandardMaterial({color:0x2f8fd0});
    const box=(name,w,h,d,x,y,z,m=stone)=>{const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),m);mesh.name=name;mesh.position.set(x,y,z);scene.add(mesh);};
    box('SITE',30,.1,24,0,-.05,0);box('L0',16,3,12,0,1.5,0);box('L1',16,3,12,0,4.7,0);box('POOL_water',6,.2,3,4,.05,9,water);
    const glb=await new GLTFExporter().parseAsync(scene,{binary:true});
    const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
    const {attachPhotoreal}=await import('/app/ui/photoreal.mjs');
    const host=document.getElementById('cwViewer');host.replaceChildren();
    window.dispose=await showDesignerModel(host,new Uint8Array(glb),{onFailure:message=>{window.failure=message;}});
    await window.gallery.refresh();
    window.photoreal=attachPhotoreal(host,{projectId:()=>project,revisionId:'plan_v2',source:'designer',gallery:window.gallery});
  },{project:PROJECT});
  await page.waitForFunction(()=>window.photoreal.inspect().enabled===true);
  const designerViews=await page.evaluate(()=>document.getElementById('cwViewer').acsViews.list());
  assert.deepEqual(designerViews.map(v=>v.name),VIEWS);
  assert.equal(designerViews[2].label,'المسبح والفناء','the designer\'s pool is found');
  const designerCamera=()=>page.evaluate(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect().camera);
  const where=await designerCamera();
  await bar.locator('.pr-video-go').click();
  const first=page.locator('dialog.pr-confirm[open]');await first.waitFor();
  assert.equal(await first.locator('.pr-cost').textContent(),'لا توجد صورة واقعية بعد في هذا المشروع، فنُعدّ أولًا صورة من العرض الحالي (نحو ٠٫٠٨ دولار) ثم الجولة منها (نحو ٠٫٣٥ دولار)؛ المجموع نحو ٠٫٤٣ دولار.');
  assert.equal(await first.locator('[name=prSource]').count(),0);
  await first.locator('button',{hasText:'ابدأ الجولة'}).click();
  await page.waitForSelector('dialog.pr-video-dialog[open]',{timeout:40000});
  const made=await page.evaluate(()=>({calls:window.fake.calls.slice(-12).map(c=>c.action),video:window.fake.video,still:window.fake.renders.find(r=>r.kind==='image')}));
  assert.equal(made.video.source_render_id,made.still.id,'the video starts from the still made first');
  assert.equal(made.video.duration,5);
  assert.ok(made.calls.indexOf('start')<made.calls.indexOf('video'));
  assert.equal(await page.locator('dialog.pr-dialog:not(.pr-video-dialog)').count(),0,'the still is not opened on its own on the way');
  assert.deepEqual(await designerCamera(),where,'the designer\'s camera stays where it was');
  await page.locator('dialog.pr-video-dialog button',{hasText:'إغلاق'}).click();
  await page.evaluate(()=>window.dispose());
  assert.deepEqual(errors,[],'no page errors');
  console.log('PASS: without a still, the page says it makes one first with both costs (٠٫٤٣ دولار), then the video from it');

  // ── the model captured from (live 2026-11-30): the approved one by default ──
  // An approved version with both models: the 3D view opens on the designer's model
  // (walking, AR/VR); a capture asked there opens the approved model first (the
  // workspace's switchSource.open), whose doors and framed windows the stills show.
  await page.evaluate(async({project,bytes,revision,receipt})=>{
    Object.assign(window.fake,{renders:[],refuse:{},remaining:5,albumsLeft:2,videosLeft:2,video:null,captures:[],failView:null});
    const THREE=await import('three');const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
    const scene=new THREE.Scene(),stone=new THREE.MeshStandardMaterial({color:0xd8cdb8});
    for(const [name,y] of [['L0',1.5],['L1',4.7]]){const mesh=new THREE.Mesh(new THREE.BoxGeometry(16,3,12),stone);mesh.name=name;mesh.position.set(0,y,0);scene.add(mesh);}
    const glb=new Uint8Array(await new GLTFExporter().parseAsync(scene,{binary:true}));
    const {showApprovedGLTF,showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
    const {attachPhotoreal}=await import('/app/ui/photoreal.mjs');
    const host=document.getElementById('cwViewer');window.opened=[];window.chosen=[];
    window.showDesigner=async preferred=>{
      window.dispose?.();host.replaceChildren();
      window.dispose=await showDesignerModel(host,glb.slice(),{onFailure:message=>{window.failure=message;}});
      window.photoreal=attachPhotoreal(host,{projectId:()=>project,revisionId:revision,source:'designer',gallery:window.gallery,
        switchSource:{preferred,choose:source=>window.chosen.push(source),open:async source=>{
          window.opened.push(source);window.dispose?.();host.replaceChildren();
          window.dispose=await showApprovedGLTF(host,new Uint8Array(bytes),revision,{receipt,onFailure:message=>{window.failure=message;}});
          return window.photoreal=attachPhotoreal(host,{projectId:()=>project,revisionId:revision,source:'approved',gallery:window.gallery});}}});
    };
    await window.gallery.refresh();await window.showDesigner('approved');
  },{project:PROJECT,bytes,revision:fixture.revision,receipt:fixture.receipt});
  await page.waitForFunction(()=>window.photoreal.inspect().enabled===true);
  assert.equal(await bar.locator('.pr-source').textContent(),'الالتقاط من: النسخة المعتمدة','the approved model is the default capture source');
  assert.deepEqual(await fits(),{page:true,controls:true,tappable:true},'the bar with «الالتقاط من» fits 393 px, 44 px targets');
  const albumCalls=await page.evaluate(()=>window.fake.calls.filter(c=>c.action==='album').length);
  await bar.locator('.pr-album-go').click();
  const sure=page.locator('dialog.pr-confirm[open]');await sure.waitFor();
  assert.ok((await sure.textContent()).includes('التكلفة التقريبية: نحو ٠٫٤٨ دولار (٦ × ٠٫٠٨ دولار).'),'the album\'s cost and confirmation as before');
  await sure.locator('button',{hasText:'ابدأ الألبوم'}).click();
  await page.waitForFunction(n=>window.fake.calls.filter(c=>c.action==='album').length===n+6,albumCalls,{timeout:60000});
  const moved=await page.evaluate(()=>({opened:window.opened,sources:window.fake.calls.filter(c=>c.action==='album').slice(-6).map(c=>c.body.view_source),
    viewer:!!document.getElementById('cwViewer').acsViewer,bar:window.photoreal.inspect().source}));
  assert.deepEqual(moved,{opened:['approved'],sources:Array(6).fill('approved'),viewer:true,bar:'approved'},'the album was drawn from the approved model: '+JSON.stringify(moved));
  await page.waitForSelector('dialog.pr-album[open]',{timeout:60000});
  await page.locator('dialog.pr-album .cw-actions button',{hasText:'إغلاق'}).click();
  await page.waitForFunction(()=>!document.querySelector('dialog.pr-album'));
  // A single image waits for the owner's camera in the approved model: nothing is sent yet.
  await page.evaluate(()=>window.showDesigner('approved'));
  await page.waitForFunction(()=>window.photoreal.inspect().source==='designer'&&window.photoreal.inspect().enabled===true);
  const starts=await page.evaluate(()=>window.fake.calls.filter(c=>c.action==='start').length);
  await bar.locator('[data-lighting=night]').click();
  await bar.locator('.pr-go').click();
  await page.waitForFunction(()=>window.photoreal.inspect().source==='approved'&&window.photoreal.inspect().note.startsWith('هذا مجسّم النسخة المعتمدة'));
  assert.equal(await page.evaluate(()=>window.fake.calls.filter(c=>c.action==='start').length),starts,'nothing sent before the owner places the camera');
  assert.deepEqual(await page.evaluate(()=>({lighting:window.photoreal.inspect().lighting,note:window.photoreal.inspect().note})),
    {lighting:'night',note:'هذا مجسّم النسخة المعتمدة: ضع الكاميرا حيث تريد ثم اضغط «صورة واقعية بالذكاء الاصطناعي».'});
  // The owner's own choice is kept: «الالتقاط من: مجسّم المصمم» draws from the designer's model.
  await page.evaluate(()=>window.showDesigner('approved'));
  await page.waitForFunction(()=>window.photoreal.inspect().source==='designer'&&window.photoreal.inspect().enabled===true);
  await bar.locator('.pr-source').click();
  assert.equal(await bar.locator('.pr-source').textContent(),'الالتقاط من: مجسّم المصمم');
  assert.deepEqual(await page.evaluate(()=>window.chosen),['designer'],'the choice is handed to the workspace, which keeps it for the version');
  await bar.locator('.pr-go').click();
  await page.waitForFunction(n=>window.fake.calls.filter(c=>c.action==='start').length===n+1,starts,{timeout:30000});
  const single=await page.evaluate(()=>({source:window.fake.calls.filter(c=>c.action==='start').at(-1).body.view_source,opened:window.opened.length}));
  assert.deepEqual(single,{source:'designer',opened:2},'drawn from the designer\'s model, nothing else opened');
  await page.waitForSelector('dialog.pr-dialog[open]',{timeout:30000});
  await page.locator('dialog.pr-dialog .cw-actions button',{hasText:'إغلاق'}).click();
  await page.evaluate(()=>window.dispose());
  assert.deepEqual(errors,[],'no page errors');
  console.log('PASS: with both models, captures come from the approved model (the album goes on there by itself, a single image waits for the camera); «الالتقاط من: مجسّم المصمم» is kept');

  // ── the CSP change is needed: the old policy blocks the clip ────────────
  const old=await context.newPage();
  await serve(old,POLICY.replace("media-src 'self' blob:","media-src 'self'"));
  await old.goto('https://photoreal.test/');
  const blocked=await old.evaluate(async mp4=>{
    const seen=[];document.addEventListener('securitypolicyviolation',e=>seen.push(e.violatedDirective));
    const v=document.createElement('video');v.muted=true;document.body.append(v);
    v.src=URL.createObjectURL(new Blob([Uint8Array.from(atob(mp4),c=>c.charCodeAt(0))],{type:'video/mp4'}));
    await new Promise(r=>{v.addEventListener('error',r,{once:true});setTimeout(r,3000);});
    return seen;
  },MP4.toString('base64'));
  assert.ok(blocked.some(d=>/media-src/.test(d)),'under media-src \'self\' the clip is refused: '+JSON.stringify(blocked));
  await old.close();
  console.log('PASS: under the previous policy (media-src \'self\') the clip would be refused: blob: is the one change needed');
}catch(error){console.error(error);process.exitCode=1;}finally{await browser?.close();fs.rmSync(output,{recursive:true,force:true});}})();
