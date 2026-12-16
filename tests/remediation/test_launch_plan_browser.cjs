'use strict';
// Launch test round 1 (2026-12-02), the 2D review plan in the shipped page, on the
// saved live warehouse and clinic (tests/remediation/fixtures/launch_round1, read by
// read-only SQL). The workspace routes, store and review are real; the generation is
// connected_workspace_browser_server.py's controlled stand-in, which builds the named
// fixture (LAUNCH_FIXTURE:<name>): no provider call, nothing paid.
//  W-1  the warehouse's four loading doors are drawn on the plan, and stay drawn
//       with the rooms' clear sizes after a lock saves a new version (FE-7);
//  W-5  the 90 × 84 m plot opens on the building, zooms and pans, and no room name is
//       cut short («…»): a name that does not fit yet appears once zoomed in;
//  C-3  the clinic's outside door named «مخرج الطوارئ» is labelled on the plan (the
//       clinic is a draft saved before the trial closed its type, FB-01);
//  C-2  the clinic's ramp and steps are drawn as a ramp and steps with their way up,
//       not as garden.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB,'app','boot','api-base.js'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const PORT=Number(process.env.ACS_LAUNCH_PLAN_PORT||8897);
// ACS_LAUNCH_PLAN_SHOTS: a folder for screenshots of the plans checked.
const SHOTS=process.env.ACS_LAUNCH_PLAN_SHOTS||'';
const shot=async(page,name)=>{if(SHOTS)await page.locator('.cw-plan-card').screenshot({path:path.join(SHOTS,name+'.png')});};

async function newProject(page,name){
 await page.locator('#cwNewProject').click();
 await page.locator('#cwProjectName').fill(name);
 await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),page.locator('#cwNewProjectForm button[type=submit]').click()]);
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('مشروعك جاهز'));
}
// The fixture as the head version of a new project, through the real generate route.
async function generateFixture(page,fixture,width){
 const job=await page.evaluate(async({fixture,width})=>{
  const session=await window.ACS_AUTH.freshSession(),url='/v1/projects/'+window.ACS.projectId+'/workspace';
  const started=await window.ACS_AUTH.acsFetchJSON(url,{action:'generate',job_id:crypto.randomUUID(),
   brief:'نموذج اختبار الإطلاق المحفوظ LAUNCH_FIXTURE:'+fixture+'؛ عرض الأرض '+width+' متر.',
   requirements:[{id:'width',metric:'site_width_m',expected:width,source:'requested',evidence:'عرض الأرض '+width+' متر',confirmed:true}],
   expected_head:null,option:'A',confirmed:true,max_provider_calls:3},session.access_token);
  return started.job?.id||started.job_id;
 },{fixture,width});
 for(let i=0;i<120;i++){
  const state=await page.evaluate(async id=>{const session=await window.ACS_AUTH.freshSession();
   return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',{action:'job',job_id:id},session.access_token);},job);
  if(state.job?.state==='SUCCEEDED'||state.job?.revision_id)return;
  assert.ok(!['FAILED','CANCELLED'].includes(state.job?.state),'the fixture generation failed: '+JSON.stringify(state.job).slice(0,600));
  await delay(500);
 }
 throw new Error('the fixture generation did not finish');
}
// A draft saved before the trial closed its type (clinics, FB-01): no generation can
// make it now, so the stand-in server puts the fixture in as the project's head.
async function seedFixture(page,fixture,width){
 const project=await page.evaluate(()=>window.ACS.projectId);
 const seeded=await fetch('http://127.0.0.1:'+PORT+'/test-seed-launch',{method:'POST',headers:{'content-type':'application/json'},
  body:JSON.stringify({project,fixture,width})});
 assert.equal(seeded.status,200,'the fixture was seeded: '+await seeded.text());
}
async function openReview(page){
 await page.reload();
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.length>0);
 if(!await page.locator('#cwReviewContent').isVisible())await page.locator('[data-step="3"]').click();
 await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:30000});
 await page.locator('#cwPlan g.cw-room').first().waitFor({state:'attached'});
}
const plan=page=>page.evaluate(()=>{
 const svg=document.querySelector('#cwPlan'),v=svg.viewBox.baseVal;
 return {view:[v.x,v.y,v.width,v.height],
  docks:[...svg.querySelectorAll('line[data-opening="dock"]')].map(l=>['x1','y1','x2','y2'].map(k=>Number(l.getAttribute(k)))),
  exits:[...svg.querySelectorAll('text.cw-exit-label')].map(t=>({text:t.textContent,x:Number(t.getAttribute('x')),y:Number(t.getAttribute('y')),vertical:/rotate/.test(t.getAttribute('transform')||'')})),
  names:[...svg.querySelectorAll('g.cw-room text.cw-room-name')].map(t=>t.textContent),
  hidden:[...svg.querySelectorAll('g.cw-room[data-name-hidden="true"]')].map(g=>g.getAttribute('aria-label')),
  site:[...svg.querySelectorAll('[data-site-feature]')].map(g=>({kind:g.dataset.siteFeature,name:g.querySelector('text')?.textContent||'',arrow:g.querySelector('[data-way-up]')?.dataset.wayUp||null,treads:g.querySelectorAll('[data-tread]').length})),
  legend:document.querySelector('#cwExtent').textContent};
});

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-launch-plan-'));
 const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(PORT),'--database',path.join(tmp,'plans.sqlite3')],{cwd:ROOT,stdio:['ignore','pipe','pipe']});
 let backendLog='';child.stdout.on('data',b=>{backendLog=(backendLog+b).slice(-8000);});child.stderr.on('data',b=>{backendLog=(backendLog+b).slice(-8000);});
 // A crash must not leave the fixture holding its port for the next suite on it.
 process.on('exit',()=>{try{child.kill();}catch(_){}});
 let browser;
 try{
  let ready=false;for(let i=0;i<80;i++){try{if((await fetch('http://127.0.0.1:'+PORT+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
  assert.ok(ready,'fixture backend did not start: '+backendLog);
  browser=await PW.launch();
  for(const width of [1440,393]){
   const context=await browser.newContext({viewport:{width,height:width>600?900:852}}),page=await context.newPage(),errors=[],routeErrors=[];
   let closing=false;
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',async route=>{
    try{
     const req=route.request(),url=new URL(req.url());
     if(url.hostname==='acs-engine.onrender.com')return await route.fulfill({response:await route.fetch({url:'http://127.0.0.1:'+PORT+url.pathname+url.search})});
     if(url.origin!==ORIGIN)return await route.abort();
     const f=path.resolve(PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
     if(!f.startsWith(PUB+path.sep)||!fs.existsSync(f)||!fs.statSync(f).isFile())return await route.fulfill({status:404,body:''});
     return await route.fulfill({status:200,headers:{'content-type':MIME[path.extname(f)]||'application/octet-stream','content-security-policy':CSP},body:fs.readFileSync(f)});
    }catch(error){
     // A poll in flight when the context closes: teardown, not product behaviour.
     if(closing||page.isClosed())return;
     routeErrors.push(String(error?.message||error).slice(0,500));
     try{await route.abort('failed');}catch(_){}
    }
   });
   await page.goto(ORIGIN+'/?signin=1');
   await page.locator('#acsAuthEmailToggle').click();await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await page.locator('#lgGo').click();
   await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('مشروعك جاهز'));

   // The warehouse (V1): four docks on the hall's south wall, offset 24.1 from its west end, 4 m apart.
   await newProject(page,'مستودع الإطلاق '+width);await generateFixture(page,'warehouse_v1',90);await openReview(page);
   let seen=await plan(page);
   assert.deepEqual(seen.docks.map(l=>[l[0],l[1],l[2],l[3]].map(v=>Math.round(v*100)/100)),
    [[28.6,46.2,31.6,46.2],[32.6,46.2,35.6,46.2],[36.6,46.2,39.6,46.2],[40.6,46.2,43.6,46.2]],'W-1: the four loading doors are drawn where the model puts them');
   assert.ok(seen.legend.includes('أبواب التحميل'),'and the legend names them: '+seen.legend);
   // W-5: the plot is 90 × 84 m; the plan opens on the rooms, not the whole plot.
   assert.ok(seen.view[2]<90&&seen.view[3]<84,'W-5: the ground floor opens on the building: '+seen.view);
   assert.ok(seen.names.every(name=>!name.endsWith('…')),'no room name is cut short: '+seen.names.filter(n=>n.endsWith('…')));
   assert.ok(seen.hidden.length>0&&seen.legend.includes('كبّر المخطط'),'the names too small for this zoom wait for a zoom, said in the legend');
   await shot(page,'warehouse-L0-'+width);
   const office='مكتب الاستلام والشحن';assert.ok(!seen.names.includes(office),'the office is too small to name at this zoom');
   assert.equal(seen.exits.length,7,'C-3 (warehouse): its six hall exits and the office corridor\'s exit are labelled: '+JSON.stringify(seen.exits));
   // The office named by zooming in on it: pick it from the list, then zoom.
   await page.evaluate(()=>{document.getElementById('cwSpacesBox').open=true;});
   await page.locator('#cwSpaces button',{hasText:office}).click();
   for(let i=0;i<4;i++)await page.locator('#cwZoomIn').click();
   seen=await plan(page);
   assert.ok(seen.view[2]<20,'zoomed in on the office: '+seen.view);
   const [ox,oz,ow,od]=[70.8,42.4,3.8,3.8],[vx,vy,vw,vh]=seen.view;
   assert.ok(ox>=vx&&oz>=vy&&ox+ow<=vx+vw&&oz+od<=vy+vh,'the chosen office is in the zoomed view: '+seen.view);
   assert.ok(seen.names.includes(office),'zoomed in, the office is named in full: '+seen.names);
   await shot(page,'warehouse-office-'+width);
   assert.equal(await page.locator('#cwSelection').isVisible(),true,'zooming keeps the chosen room open for editing');
   // Drag pans a zoomed plan; a drag is not a tap on a room.
   const box=await page.locator('#cwPlan').boundingBox(),before=seen.view;
   await page.mouse.move(box.x+box.width/2,box.y+box.height/2);await page.mouse.down();await page.mouse.move(box.x+box.width/2-120,box.y+box.height/2,{steps:6});await page.mouse.up();
   seen=await plan(page);assert.ok(seen.view[0]>before[0]+1,'dragging left moves the plan east: '+before+' → '+seen.view);
   await page.locator('#cwZoomAll').click();seen=await plan(page);
   assert.ok(seen.view[2]>=90&&seen.view[3]>=84,'«الأرض كاملة» shows the whole plot: '+seen.view);
   // Launch QA round 2 (W-101): the truck yard and the truck stalls are named on the plan, a path is not.
   const paved=seen.site.filter(f=>f.kind==='paving').map(f=>f.name).filter(Boolean);
   for(const name of ['ساحة الشاحنات','موقف شاحنة 1','موقف شاحنة 2'])assert.ok(paved.includes(name),'W-101: «'+name+'» is named on the plan: '+paved);
   assert.ok(!paved.includes('ممر المشاة إلى المكتب'),'a 2.5 m path keeps no name: '+paved);
   const stall=await page.evaluate(()=>{const t=[...document.querySelectorAll('#cwPlan [data-site-feature="paving"] text')].find(t=>t.textContent==='موقف شاحنة 1'),b=t.getBBox();
    return {vertical:/rotate/.test(t.getAttribute('transform')||''),long:Math.max(b.width,b.height),thick:Math.min(b.width,b.height)};});
   assert.ok(stall.vertical&&stall.long<=18&&stall.thick<=4,'the name of a 4 × 18 m stall runs along it and stays within it: '+JSON.stringify(stall));
   await shot(page,'warehouse-plot-'+width);
   await page.locator('#cwZoomFit').click();seen=await plan(page);assert.ok(seen.view[2]<90,'«المبنى» fits the building again');
   // QA 2026-12-08 (FE-7): a lock saves a new version, and the plan redrawn from the
   // command's answer lost its loading doors and showed axis sizes until a reload.
   const spaces=()=>page.evaluate(()=>[...document.querySelectorAll('#cwSpaces button')].map(b=>b.textContent));
   const firstSpaces=await spaces(),firstVersion=await page.locator('#cwRevision').inputValue();
   assert.ok(firstSpaces.filter(t=>t.includes('صافية')).length>=3,'the first draw lists the rooms\' clear sizes: '+firstSpaces);
   await page.evaluate(()=>{document.getElementById('cwSpacesBox').open=true;});
   await page.locator('#cwSpaces button',{hasText:office}).click();
   await page.locator('#cwLock').click();
   await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('حُفظ القفل'));
   assert.notEqual(await page.locator('#cwRevision').inputValue(),firstVersion,'the lock is a new version');
   seen=await plan(page);
   assert.deepEqual(seen.docks.map(l=>[l[0],l[1],l[2],l[3]].map(v=>Math.round(v*100)/100)),
    [[28.6,46.2,31.6,46.2],[32.6,46.2,35.6,46.2],[36.6,46.2,39.6,46.2],[40.6,46.2,43.6,46.2]],'FE-7: the four loading doors stay drawn after a lock');
   assert.equal(seen.exits.length,7,'FE-7: and the exits stay labelled');
   assert.deepEqual(await spaces(),firstSpaces,'FE-7: the rooms keep their clear sizes after a lock, as first drawn');
   // The office floor (L1) opens on the office.
   await page.locator('#cwLevel').selectOption('1');seen=await plan(page);
   assert.ok(seen.view[2]<20&&seen.view[3]<20,'the office floor opens on the office: '+seen.view);
   assert.ok(seen.names.includes('مكتب المدير')&&seen.names.every(n=>!n.endsWith('…')),'and names its rooms in full: '+seen.names);
   assert.equal(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth<=innerWidth),true,'no sideways scroll');
   console.log('PASS W-1, W-5 at '+width+'px: four loading doors drawn, the 90 × 84 m plot opens on the building, zooms, pans and names every room in full once it fits');

   // The clinic: the emergency exit is labelled; ramp and steps are not garden.
   // A clinic saved before the trial (FB-01: no new clinic is generated) is still drawn.
   await newProject(page,'عيادة الإطلاق '+width);await seedFixture(page,'clinic_v1',18);await openReview(page);
   seen=await plan(page);await shot(page,'clinic-L0-'+width);
   assert.equal(seen.exits.length,1,'C-3: the clinic\'s one outside emergency exit is labelled: '+JSON.stringify(seen.exits));
   assert.equal(seen.exits[0].text,'مخرج طوارئ');
   assert.ok(seen.exits[0].x>16&&seen.exits[0].y>13.75&&seen.exits[0].y<15.8&&seen.exits[0].vertical,'outside the corridor\'s east wall, along it: '+JSON.stringify(seen.exits[0]));
   const byName=Object.fromEntries(seen.site.map(f=>[f.name,f]));
   assert.equal(byName['منحدر ذوي الإعاقة']?.kind,'ramp','C-2: the accessible ramp is a ramp: '+JSON.stringify(seen.site));
   assert.equal(byName['منحدر ذوي الإعاقة'].arrow,'E','climbing east, to the entrance landing');
   assert.equal(byName['درجات المدخل']?.kind,'steps');assert.equal(byName['درجات المدخل'].arrow,'S');assert.equal(byName['درجات المدخل'].treads,2,'three risers, two tread lines');
   assert.equal(seen.site.filter(f=>f.kind==='green').map(f=>f.name).join(),'تشجير','only the planting is green');
   assert.ok(seen.legend.includes('المنحدرات والدرجات'),'the legend explains them');
   assert.deepEqual(errors,[],'no page errors');
   console.log('PASS C-3, C-2 (plan) at '+width+'px: «مخرج طوارئ» beside the clinic\'s exit; its ramp and steps drawn as such with their way up');
   assert.deepEqual(routeErrors,[],'request routing failed');
   closing=true;await context.close();
  }
 }catch(error){console.error(error);console.error(backendLog.slice(-3000));process.exitCode=1;}
 finally{await browser?.close();child.kill();}
})();
