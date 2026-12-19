'use strict';
// «صورة واقعية بالذكاء الاصطناعي» in real Three/WebGL on a phone (393 px): the
// designer's model and the approved model each get the button; the still is the
// view as the owner placed it (the camera does not move), a PNG with its long
// side at 1536 px; the time of day is sent; the image opens with its permanent
// caption and downloads with it; the render is listed under «صور تخيلية»; a
// refusal is shown in Arabic; without the service the button says so. The
// server is a stand-in inside the page (window.ACS_AUTH): nothing leaves the
// browser and nothing is paid. acs_photoreal.py is tested in test_photoreal.py.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const PROJECT='11111111-1111-4111-8111-111111111111';
const CAPTION='صورة تخيلية للعرض — المرجع هو المخططات والمجسّم';
const output=fs.mkdtempSync(path.join(os.tmpdir(),'acs-photoreal-'));
// Screenshots for review when ACS_VISUAL_OUTPUT names a folder (as test_approved_viewer_browser.cjs).
const shots=process.env.ACS_VISUAL_OUTPUT?path.resolve(process.env.ACS_VISUAL_OUTPUT):null;
if(shots)fs.mkdirSync(shots,{recursive:true});
const shoot=async(page,name)=>{if(shots)await page.screenshot({path:path.join(shots,'photoreal-393-'+name+'.png'),fullPage:false});};
execFileSync(process.env.PYTHON||'python3',['tests/remediation/approved_viewer_fixtures.py',output],{cwd:ROOT,stdio:'ignore'});
const fixture=JSON.parse(fs.readFileSync(path.join(output,'fixtures.json'),'utf8')).find(f=>f.kind==='residential');
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/app/styles/connected-workspace.css">
<script type="importmap">{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}</script>
</head><body><main id="designWorkspace"><section class="cw-card cw-final" data-step-panel="4"><h2>المخطط المعتمد</h2><div id="cwViewer"></div></section></main></body></html>`;

// The server as the page meets it: list, start, status, file (acs_photoreal.handle).
async function installServer(page){
  await page.evaluate(({project})=>{
    const fake=window.fake={calls:[],renders:[],enabled:true,perDay:5,remaining:5,polls:0,refuse:null,image:null};
    const fail=(code,message,status)=>Object.assign(new Error(message),{code,status});
    window.ACS_AUTH={freshSession:async()=>({access_token:'fixture-token'}),
      acsFetchJSON:async(path,body,token,timeout)=>{
        fake.calls.push({path,action:body.action,token,timeout,body:{...body,capture_base64:body.capture_base64?body.capture_base64.length:undefined}});
        if(path!=='/v1/projects/'+project+'/workspace/photoreal')throw fail('ROUTE','route',404);
        if(body.action==='list')return {ok:true,enabled:fake.enabled,unlimited:false,per_day:fake.perDay,remaining:fake.remaining,renders:fake.renders.slice().reverse()};
        if(body.action==='start'){
          if(!fake.enabled)throw fail('PHOTOREAL_NOT_CONFIGURED','الخدمة غير مفعّلة بعد.',503);
          if(fake.refuse)throw fail(fake.refuse.code,fake.refuse.message,fake.refuse.status);
          const bytes=Uint8Array.from(atob(body.capture_base64),c=>c.charCodeAt(0)),view=new DataView(bytes.buffer);
          fake.capture={signature:[...bytes.slice(0,8)],width:view.getUint32(16),height:view.getUint32(20),bytes:bytes.length,blob:new Blob([bytes],{type:'image/png'})};
          const render={id:body.render_id,state:'RUNNING',lighting:body.lighting,view_source:body.view_source,revision_id:body.revision_id,created_at:'2026-11-30T12:00:00Z',image:false};
          fake.renders.push(render);fake.remaining--;return {ok:true,render};
        }
        const render=fake.renders.find(r=>r.id===body.render_id);
        if(!render)throw fail('PHOTOREAL_NOT_FOUND','الصورة غير متاحة في هذا المشروع.',404);
        if(body.action==='status'){if(++fake.polls>=2)Object.assign(render,{state:'SUCCEEDED',image:true,finished_at:'2026-11-30T12:00:30Z'});return {ok:true,render};}
        if(body.action==='file'){
          const canvas=document.createElement('canvas');canvas.width=320;canvas.height=180;const ctx=canvas.getContext('2d');
          ctx.fillStyle='#b9a77f';ctx.fillRect(0,0,320,180);   // an opaque image, as fal returns
          ctx.fillStyle='#87a9c4';ctx.fillRect(0,0,320,110);ctx.fillStyle='#c9b48f';ctx.fillRect(60,60,200,90);
          const data=canvas.toDataURL('image/png').split(',')[1];return {ok:true,media_type:'image/png',data_base64:data,render};
        }
        throw fail('PLAN_COMMAND_NOT_SUPPORTED','الأمر غير مدعوم.',400);
      }};
  },{project:PROJECT});
}
// Where the caption band sits in a downloaded image: the band's colour on every
// row of the bottom band and on none at the top, and no transparent pixel
// anywhere (live bug 2026-11-30: the band was drawn at y=0 over the image and a
// transparent strip was left at the bottom, because the bitmap was closed before
// its height was read).
const bandCheck=(page,file,imageHeight)=>page.evaluate(async({data,imageHeight})=>{
  const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
  const bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
  const canvas=document.createElement('canvas');canvas.width=bitmap.width;canvas.height=bitmap.height;
  const ctx=canvas.getContext('2d');ctx.drawImage(bitmap,0,0);const pixels=ctx.getImageData(0,0,canvas.width,canvas.height).data;
  const at=(x,y)=>{const i=(y*canvas.width+x)*4;return [pixels[i],pixels[i+1],pixels[i+2],pixels[i+3]];};
  const isBand=([r,g,b,a])=>a===255&&Math.abs(r-0x14)<=3&&Math.abs(g-0x23)<=3&&Math.abs(b-0x1d)<=3;
  let transparent=0;for(let i=3;i<pixels.length;i+=4)if(pixels[i]<255)transparent++;
  const band=canvas.height-imageHeight,rows=[];
  for(let y=0;y<canvas.height;y++)rows.push(isBand(at(0,y))&&isBand(at(canvas.width-1,y)));
  return {width:canvas.width,height:canvas.height,band,transparent,
    bandAtBottom:band>=40&&rows.slice(imageHeight).every(Boolean),
    imageAtTop:!rows.slice(0,imageHeight).some(Boolean)};
},{data:file.toString('base64'),imageHeight});

// What the still shows: not blank (the model, its sky and ground).
const stillPixels=page=>page.evaluate(async()=>{
  const bitmap=await createImageBitmap(window.fake.capture.blob),canvas=document.createElement('canvas');canvas.width=64;canvas.height=64;
  const ctx=canvas.getContext('2d');ctx.drawImage(bitmap,0,0,64,64);const data=ctx.getImageData(0,0,64,64).data;const seen=new Set();
  for(let i=0;i<data.length;i+=4)seen.add((data[i]>>4)+','+(data[i+1]>>4)+','+(data[i+2]>>4));return {colours:seen.size,alpha:data[3]};});

(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  const context=await browser.newContext({viewport:{width:393,height:852},deviceScaleFactor:3,isMobile:true,hasTouch:true,acceptDownloads:true});
  const page=await context.newPage(),errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());if(url.hostname!=='photoreal.test')return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({contentType:url.pathname.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
  });
  await page.goto('https://photoreal.test/');
  await installServer(page);

  // ── the designer's model ───────────────────────────────────────────────
  await page.evaluate(async({project})=>{
    const THREE=await import('three');const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
    const scene=new THREE.Scene(),stone=new THREE.MeshStandardMaterial({color:0xd8cdb8}),glass=new THREE.MeshStandardMaterial({color:0x35506a});
    const box=(name,w,h,d,x,y,z,m=stone)=>{const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),m);mesh.name=name;mesh.position.set(x,y,z);scene.add(mesh);};
    box('SITE',30,.1,24,0,-.05,0);box('L0',16,3,12,0,1.5,0);box('L1',16,3,12,0,4.7,0);box('L0_window',3,1.4,.1,-3,1.6,6.05,glass);
    const glb=await new GLTFExporter().parseAsync(scene,{binary:true});
    const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
    const {attachPhotoreal,createRenderGallery}=await import('/app/ui/photoreal.mjs');
    const host=document.getElementById('cwViewer');
    window.dispose=await showDesignerModel(host,new Uint8Array(glb),{onFailure:message=>{window.failure=message;}});
    window.gallery=createRenderGallery(document.querySelector('[data-step-panel="4"]'),{projectId:()=>project});
    window.photoreal=attachPhotoreal(host,{projectId:()=>project,revisionId:'plan_v2',source:'designer',gallery:window.gallery});
  },{project:PROJECT});
  await page.waitForFunction(()=>window.photoreal.inspect().enabled===true);
  const bar=page.locator('#cwViewer .pr-bar');
  assert.equal(await bar.locator('.pr-title').textContent(),'صورة واقعية بالذكاء الاصطناعي');
  assert.deepEqual(await bar.locator('.pr-lights button').allTextContents(),['نهار','غروب','ليل']);
  assert.equal(await bar.locator('[data-lighting=day]').getAttribute('aria-checked'),'true','نهار is chosen first');
  assert.equal(await bar.locator('.pr-go').textContent(),'صورة واقعية بالذكاء الاصطناعي');
  const note=await bar.locator('.pr-note').textContent();
  assert.ok(note.includes('خدمة خارجية لمعالجة الصور')&&!note.includes('fal.ai')&&note.includes('متبقٍّ لك اليوم: 5 من 5'),note);
  const fits=()=>page.evaluate(()=>({page:document.querySelector('#designWorkspace').scrollWidth<=innerWidth&&document.documentElement.scrollWidth<=innerWidth,
    controls:[...document.querySelectorAll('.pr-bar button, .pr-bar .pr-note')].every(n=>{const r=n.getBoundingClientRect();return r.left>=-1&&r.right<=innerWidth+1&&r.width>0;}),
    tappable:[...document.querySelectorAll('.pr-bar button')].every(n=>n.getBoundingClientRect().height>=44)}));
  assert.deepEqual(await fits(),{page:true,controls:true,tappable:true},'the bar fits a 393 px phone, with 44 px targets');
  await bar.scrollIntoViewIfNeeded();await shoot(page,'bar');
  console.log('PASS: the designer model offers «صورة واقعية بالذكاء الاصطناعي» with نهار / غروب / ليل, fitting 393 px');

  const camera=()=>page.evaluate(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect().camera);
  const before=await camera();
  await bar.locator('[data-lighting=sunset]').click();
  assert.equal(await bar.locator('[data-lighting=sunset]').getAttribute('aria-checked'),'true');
  // Changing a cutaway to an exterior is a camera choice, never consent to spend.
  await page.evaluate(()=>{
    const host=document.getElementById('cwViewer');
    host.acsCutaway=()=>true;
    host.acsExterior=()=>{window.checkedExterior=true;return true;};
  });
  await bar.locator('.pr-go').click();
  const cut=page.locator('dialog.pr-confirm[open]');
  assert.ok((await cut.innerText()).includes('الدور مكشوف الآن'));
  await cut.locator('button',{hasText:'اعرض الواجهة أولًا'}).click();
  await page.waitForFunction(()=>window.checkedExterior===true);
  assert.equal(await page.evaluate(()=>window.fake.calls.filter(c=>c.action==='start').length),0);
  await page.evaluate(()=>{const host=document.getElementById('cwViewer');delete host.acsCutaway;delete host.acsExterior;});
  // Rule 5 (live QA 2026-12-02): the single image starts only once confirmed with its cost.
  await bar.locator('.pr-go').click();
  const sure=page.locator('dialog.pr-confirm[open]');await sure.waitFor();
  const sureText=await sure.textContent();
  for(const words of ['التكلفة التقريبية: نحو 0.08 دولار للصورة، مجانًا في الفترة التجريبية.','الإضاءة: غروب','متبقٍّ لك اليوم: 5 من 5 صورة.'])
    assert.ok(sureText.includes(words),words+' in: '+sureText);
  await sure.locator('button',{hasText:'إلغاء'}).click();
  await page.waitForFunction(()=>!document.querySelector('dialog.pr-confirm'));
  assert.equal(await page.evaluate(()=>window.fake.calls.filter(c=>c.action==='start').length),0,'cancelled: nothing is sent');
  await bar.locator('.pr-go').click();
  await page.locator('dialog.pr-confirm[open] button',{hasText:'ابدأ الصورة'}).click();
  await page.waitForFunction(()=>window.fake.calls.some(c=>c.action==='start'));
  const start=await page.evaluate(()=>window.fake.calls.find(c=>c.action==='start'));
  assert.equal(start.path,'/v1/projects/'+PROJECT+'/workspace/photoreal');
  assert.deepEqual([start.body.lighting,start.body.view_source,start.body.revision_id],['sunset','designer','plan_v2']);
  assert.match(start.body.render_id,/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.ok(start.timeout>=60000,'the upload of a 4 MB still has time on a phone');
  const shot=await page.evaluate(()=>{const c=window.fake.capture;return {signature:c.signature,width:c.width,height:c.height,bytes:c.bytes};});
  assert.deepEqual(shot.signature,[137,80,78,71,13,10,26,10],'a PNG');
  assert.equal(Math.max(shot.width,shot.height),1536,'its long side is 1536 px: '+shot.width+'x'+shot.height);
  const stage=await page.evaluate(()=>{const c=document.querySelector('#cwViewer canvas');return {w:c.clientWidth,h:c.clientHeight};});
  assert.ok(Math.abs(shot.width/shot.height-stage.w/stage.h)<0.01,'the framing of the view on screen');
  assert.ok(shot.bytes<=4*1024*1024);
  const pixels=await stillPixels(page);
  assert.ok(pixels.colours>=3&&pixels.alpha===255,'the still shows the model, not a blank buffer: '+JSON.stringify(pixels));
  assert.deepEqual(await camera(),before,'the camera stays where the owner placed it');
  const waiting=await page.evaluate(()=>window.photoreal.inspect());
  assert.equal(waiting.working,true);assert.equal(waiting.disabled,true,'one render at a time');
  assert.ok(waiting.note.includes('جارٍ إعداد الصورة الواقعية'),waiting.note);
  console.log('PASS: the still is the owner\'s view (camera unchanged), a PNG of 1536 px on the long side, sent with غروب');

  // The image opens with its caption; it downloads with it; it is listed.
  await page.waitForSelector('dialog.pr-dialog[open]',{timeout:20000});
  const dialog=page.locator('dialog.pr-dialog');await shoot(page,'dialog');
  assert.equal(await dialog.locator('figcaption').textContent(),CAPTION);
  assert.equal(await dialog.locator('figure img').evaluate(img=>img.complete&&img.naturalWidth>0),true);
  assert.equal(await dialog.locator('button',{hasText:'إغلاق الشرح'}).count(),0,'the caption has no close button');
  const compare=dialog.locator('.pr-compare');
  const originalUrl=await dialog.locator('figure img').getAttribute('src');
  await compare.click();
  await dialog.locator('button',{hasText:'العودة للصورة التخيلية'}).waitFor();
  assert.notEqual(await dialog.locator('figure img').getAttribute('src'),originalUrl);
  assert.match(await dialog.locator('figcaption').textContent(),/اللقطة الأصلية/);
  await compare.click();
  assert.equal(await dialog.locator('figure img').getAttribute('src'),originalUrl);
  assert.equal(await dialog.locator('figcaption').textContent(),CAPTION);
  const [download]=await Promise.all([page.waitForEvent('download'),dialog.locator('button',{hasText:'تنزيل الصورة'}).click()]);
  // Live 2026-11-30: the Arabic name came out as «download», no extension. ASCII, saying AI-render.
  assert.equal(download.suggestedFilename(),'ACS-11111111-AI-render-image-sunset-2026-11-30-1200.png');
  const saved=path.join(output,'download.png');await download.saveAs(saved);
  const file=fs.readFileSync(saved);
  assert.deepEqual([...file.subarray(0,8)],[137,80,78,71,13,10,26,10]);
  assert.ok(file.readUInt32BE(20)>180,'the caption band is added under the image ('+file.readUInt32BE(20)+' px high)');
  const band=await bandCheck(page,file,180);
  assert.deepEqual([band.width,band.transparent,band.bandAtBottom,band.imageAtTop],[320,0,true,true],
    'the caption band sits at the bottom, the image above it, no transparent rows: '+JSON.stringify(band));
  const dialogFits=await dialog.evaluate(d=>{const r=d.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth;});
  assert.equal(dialogFits,true,'the image fits the phone');
  await dialog.locator('button',{hasText:'إغلاق'}).click();
  await page.waitForFunction(()=>!document.querySelector('dialog.pr-dialog'),null,{timeout:5000});
  await page.waitForFunction(()=>!document.getElementById('cwRenders').hidden);
  assert.equal(await page.locator('#cwRendersTitle').textContent(),'صور تخيلية');
  const listed=await page.locator('#cwRenders .pr-list button').allTextContents();
  assert.equal(listed.length,1);assert.ok(listed[0].startsWith('صورة تخيلية · غروب'),listed[0]);
  assert.ok((await page.locator('#cwViewer .pr-note').textContent()).includes('«صور تخيلية»'));
  await page.locator('#cwRenders .pr-list button').click();
  await page.waitForSelector('dialog.pr-dialog[open]');
  assert.equal(await page.locator('dialog.pr-dialog figcaption').textContent(),CAPTION,'opened again from the list, with its caption');
  await page.locator('dialog.pr-dialog button',{hasText:'إغلاق'}).click();
  await page.waitForFunction(()=>!document.querySelector('dialog.pr-dialog'),null,{timeout:5000});
  console.log('PASS: the image opens with «'+CAPTION+'», downloads with it (the band at the bottom, no transparent rows), and is listed under «صور تخيلية»');

  // A refusal is said in Arabic where the owner is.
  await page.evaluate(()=>{window.fake.refuse={code:'PHOTOREAL_ACCOUNT_DAILY_LIMIT',status:409,
    message:'لكل حساب 5 صور واقعية يوميًا. يمكنك طلب صورة جديدة بعد 24 ساعة من أقدم صورك اليوم.'};});
  await bar.locator('.pr-go').click();
  await page.locator('dialog.pr-confirm[open] button',{hasText:'ابدأ الصورة'}).click();
  await page.waitForFunction(()=>document.querySelector('.pr-bar .pr-note').classList.contains('bad'));
  assert.ok((await bar.locator('.pr-note').textContent()).startsWith('لكل حساب 5 صور واقعية يوميًا'));
  assert.equal(await bar.locator('.pr-go').isDisabled(),true,'no sixth press today');
  await page.evaluate(()=>{window.fake.refuse={code:'PHOTOREAL_PROVIDER_BUSY',status:503,message:'Upstream 503 Traceback'};window.fake.remaining=3;});
  await page.evaluate(()=>window.dispose());
  assert.equal(await page.evaluate(()=>typeof document.getElementById('cwViewer').acsStill),'undefined','the hook leaves with its viewer');
  console.log('PASS: a refusal shows the server\'s Arabic message and the button waits');

  // ── the approved model ─────────────────────────────────────────────────
  const bytes=[...fs.readFileSync(path.join(output,fixture.gltf))];
  await page.evaluate(async({bytes,revision,receipt,project})=>{
    const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');
    const {attachPhotoreal}=await import('/app/ui/photoreal.mjs');
    const host=document.getElementById('cwViewer');host.replaceChildren();
    window.dispose=await showApprovedGLTF(host,new Uint8Array(bytes),revision,{receipt,onFailure:message=>{window.failure=message;}});
    window.photoreal=attachPhotoreal(host,{projectId:()=>project,revisionId:revision,source:'approved',gallery:window.gallery});
  },{bytes,revision:fixture.revision,receipt:fixture.receipt,project:PROJECT});
  await page.waitForFunction(()=>window.photoreal.inspect().enabled===true);
  const approvedCamera=()=>page.evaluate(()=>{const s=document.getElementById('cwViewer').acsViewer.inspect();return {camera:s.camera,target:s.target,view:s.view};});
  const placed=await approvedCamera();
  await bar.locator('[data-lighting=night]').click();
  await bar.locator('.pr-go').click();
  await page.locator('dialog.pr-confirm[open] button',{hasText:'ابدأ الصورة'}).click();
  await page.waitForFunction(()=>document.querySelector('.pr-bar .pr-note').classList.contains('bad'));
  assert.ok(/^تعذّر إعداد الصورة الواقعية/.test(await bar.locator('.pr-note').textContent()),'an English or technical message never reaches the owner');
  await page.evaluate(()=>{window.fake.refuse=null;});
  await bar.locator('.pr-go').click();
  await page.locator('dialog.pr-confirm[open] button',{hasText:'ابدأ الصورة'}).click();
  await page.waitForSelector('dialog.pr-dialog[open]',{timeout:20000});
  const sent=await page.evaluate(()=>window.fake.calls.filter(c=>c.action==='start').at(-1).body);
  assert.deepEqual([sent.lighting,sent.view_source,sent.revision_id],['night','approved',fixture.revision]);
  const approvedShot=await page.evaluate(()=>({width:window.fake.capture.width,height:window.fake.capture.height}));
  assert.equal(Math.max(approvedShot.width,approvedShot.height),1536);
  assert.ok((await stillPixels(page)).colours>=3,'the approved model is in the still');
  assert.deepEqual(await approvedCamera(),placed,'the approved view keeps its camera too');
  assert.equal(await page.evaluate(()=>document.getElementById('cwViewer').acsViewer.inspect().lastFrame.mode),'settled','and is drawn again as it was');
  await page.locator('dialog.pr-dialog button',{hasText:'إغلاق'}).click();
  await page.waitForFunction(()=>!document.querySelector('dialog.pr-dialog'),null,{timeout:5000});
  assert.deepEqual(await fits(),{page:true,controls:true,tappable:true});
  console.log('PASS: the approved model offers the same button; its camera and view are kept; ليل is sent');

  // Owner 2026-11-30: the renders a day are the server's per_day; at 100 or more
  // (opened to everyone at 1000) the server sends no count left, and none is said.
  const noted=async(perDay,remaining)=>{
    await page.evaluate(async({project,perDay,remaining})=>{Object.assign(window.fake,{perDay,remaining});
      const {attachPhotoreal}=await import('/app/ui/photoreal.mjs');
      window.photoreal=attachPhotoreal(document.getElementById('cwViewer'),{projectId:()=>project,revisionId:null,source:'approved'});},{project:PROJECT,perDay,remaining});
    await page.waitForFunction(()=>window.photoreal.inspect().enabled===true&&!window.photoreal.inspect().note.startsWith('جارٍ'));
    return {note:await bar.locator('.pr-note').textContent(),disabled:await bar.locator('.pr-go').isDisabled()};
  };
  const open=await noted(1000,null);
  assert.ok(open.note.includes('خدمة خارجية لمعالجة الصور')&&!open.note.includes('fal.ai')&&!open.note.includes('متبقٍّ')&&!open.note.includes('من ٥')&&!open.note.includes('من 5')&&!open.disabled,JSON.stringify(open));
  assert.ok((await noted(3,2)).note.endsWith(' متبقٍّ لك اليوم: 2 من 3.'),'a limit in force is said with its own number');
  const spent=await noted(3,0);
  assert.ok(spent.note.endsWith(' استخدمت صور اليوم كلها (3)؛ تتاح صورة جديدة بعد 24 ساعة من أقدمها.')&&spent.disabled,JSON.stringify(spent));
  console.log('PASS: the renders left today use the server\'s number, and with no practical limit nothing is counted');

  // Without FAL_KEY the button says the service is not on yet.
  await page.evaluate(async({project})=>{window.fake.enabled=false;
    const {attachPhotoreal}=await import('/app/ui/photoreal.mjs');
    window.photoreal=attachPhotoreal(document.getElementById('cwViewer'),{projectId:()=>project,revisionId:null,source:'approved'});},{project:PROJECT});
  await page.waitForFunction(()=>window.photoreal.inspect().enabled===false);
  assert.equal(await page.locator('#cwViewer .pr-bar').count(),1,'one bar per view');
  assert.equal(await bar.locator('.pr-note').textContent(),'الخدمة غير مفعّلة بعد.');
  assert.equal(await bar.locator('.pr-go').isDisabled(),true);
  await page.evaluate(()=>window.dispose());
  assert.deepEqual(errors,[],'no page errors');
  console.log('PASS: without the service the button is off and says «الخدمة غير مفعّلة بعد»');
}catch(error){console.error(error);process.exitCode=1;}finally{await browser?.close();fs.rmSync(output,{recursive:true,force:true});}})();
