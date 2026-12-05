'use strict';
// Audit 2026-11-29 (UXF-01): a first visit opened straight into the sample
// building, with no word on what ACS does and no visible way to sign up.
// Owner 2026-12-05: «ابغى صورة واجهة الزائر بالصورة شبه الحقيقيه مع مخططها» — the
// landing shows a real result: the near-real picture of a villa and the plan
// sheet of the same design. Served like production (real CSP, every backend
// request aborted), at phone and desktop size:
//  - «/» shows the picture and its plan, says what ACS delivers, that it is free
//    during the beta and concept-only, with «ابدأ مجانًا» to sign-in and
//    «تجوّل في المثال»; the picture carries the product's own «صورة تخيلية» caption;
//  - on a phone the landing is the whole page: one figure fills the top and the
//    other is a small picture that swaps with it; on a desktop both stand side by
//    side; the full plan sheet opens from the plan's caption;
//  - a phone on its side has the figure beside the words with both actions in
//    view; an upright tablet has the two figures across the top;
//  - it is the home page of a visitor with no project on this device; one who
//    has a project sees it once, with «متابعة مشروعي», then opens on the project;
//  - the engine's demo building, this page's example before the apartment sample,
//    is nobody's project when a device still holds it (the owner's phone,
//    2026-12-05: it came back under «متابعة مشروعي», its rooms unnamed and apart):
//    today's example stays behind the landing; an apartment sample that differs
//    from today's may be the visitor's work and comes back;
//  - a browser that used a version before the launch starts as a new visitor's:
//    what it saved then (the owner's Safari, 2026-12-05: a list of rooms the old
//    generator drew as a row of boxes on three storeys, opened first as «استُعيد
//    المشروع المحلي») is not read, and stays on the device untouched;
//  - our own links (?guest=1, examples) open without it; «intro=1» previews it;
//  - «دخول» is visible in the bar at every phone width, and no label is cut;
//  - the keyboard reaches «ابدأ مجانًا» right after the skip links, and Escape
//    hands focus on to the project bar (review 2026-11-30 #28);
//  - the page carries a description and a share image, and the showcase files
//    are plain pictures of a size a phone can load.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-intro.test';

async function cutLabels(page){
 return page.locator('#acsGuestBanner .guest-controls > *').evaluateAll(nodes=>nodes
  .filter(n=>n.offsetParent).filter(n=>n.scrollWidth>n.clientWidth+1).map(n=>n.id));
}

// Review 2026-11-30 (#28): appended at the end of the page, «ابدأ مجانًا» was the
// 49th Tab stop on a desktop and the 11th on a phone. It now follows the skip
// links, and closing it from the keyboard does not drop focus to the top.
async function keyboard(page,size){
 assert.equal(await page.evaluate(()=>[...document.querySelectorAll('body > a.acs-skip')].at(-1)?.nextElementSibling?.id),
  'guestIntro',size.name+': the card comes right after the skip links');
 const stops=[];
 for(let i=0;i<4;i++){
  await page.keyboard.press('Tab');
  stops.push(await page.evaluate(()=>document.activeElement.id||document.activeElement.className));
 }
 assert.deepEqual(stops,['acs-skip','acs-skip','guestIntroClose','guestIntroStart'],size.name+': «ابدأ مجانًا» is the fourth Tab stop');
 await page.keyboard.press('Escape');
 await page.locator('#guestIntro').waitFor({state:'detached'});
 assert.equal(await page.evaluate(()=>document.activeElement?.id),'guestStart',size.name+': Escape hands focus on to the project bar');
}

// The picture and the plan of the same design: both arrive, both are in view, and
// the picture says in the product's own words that it is not the reference.
async function showcase(page,size,vp){
 await page.waitForFunction(()=>[...document.querySelectorAll('#guestIntro img')].every(i=>i.complete&&i.naturalWidth>0));
 const at=await page.evaluate(()=>{
  const box=q=>{const n=document.querySelector(q);if(!n||!n.offsetParent)return null;const b=n.getBoundingClientRect();return {x:b.x,y:b.y,w:b.width,h:b.height};};
  return {picture:box('.guest-intro-picture img'),plan:box('.guest-intro-plan img'),swap:box('#guestIntroSwap'),sheet:box('#guestIntroSheet'),
   main:document.querySelector('.guest-intro-gallery').dataset.main,alts:[...document.querySelectorAll('#guestIntro img')].map(i=>i.alt.length>10),
   caption:document.querySelector('.guest-intro-picture figcaption').textContent,inline:document.querySelectorAll('#guestIntro [style]').length};
 });
 assert.ok(at.caption.includes('صورة تخيلية للعرض — المرجع هو المخططات والمجسّم'),size.name+': the picture carries the product\'s own caption');
 assert.deepEqual(at.alts,[true,true],size.name+': both pictures are described');
 assert.equal(at.inline,0,size.name+': no inline style (the CSP would drop it)');
 assert.equal(await page.locator('#guestIntroSheet').getAttribute('href'),'/showcase/villa-plan.svg');
 const inside=b=>b&&b.x>=-1&&b.y>=-1&&b.x+b.w<=vp.width+1&&b.y+b.h<=vp.height+1;
 assert.ok(inside(at.picture)&&inside(at.plan),size.name+': the picture and its plan are both on the screen');
 if(!size.isMobile){
  assert.equal(at.swap,null,size.name+': side by side, nothing to swap');
  assert.ok(at.picture.h>=380&&at.plan.h>=380,size.name+': both figures are large ('+at.picture.h+', '+at.plan.h+')');
  assert.ok(Math.abs(at.picture.y-at.plan.y)<2&&at.picture.x>at.plan.x+at.plan.w,size.name+': the picture stands before its plan');
  assert.ok(at.sheet,size.name+': the full sheet opens from the plan\'s caption');
  return;
 }
 assert.equal(at.main,'picture');
 assert.ok(at.picture.w>=vp.width-1&&at.picture.h>=vp.height*0.4,size.name+': the picture fills the top of the page ('+at.picture.h+')');
 assert.ok(at.plan.w<120&&at.swap&&at.swap.w>=44&&at.swap.h>=44,size.name+': the plan is a small picture a finger can press');
 await G.press(page,size,'#guestIntroSwap');
 const swapped=await page.evaluate(()=>{const b=q=>document.querySelector(q).getBoundingClientRect();
  return {main:document.querySelector('.guest-intro-gallery').dataset.main,plan:b('.guest-intro-plan img').height,picture:b('.guest-intro-picture img').width,
   sheet:!!document.getElementById('guestIntroSheet').offsetParent,label:document.getElementById('guestIntroSwap').textContent};});
 assert.deepEqual([swapped.main,swapped.label,swapped.sheet],['plan','الصورة',true],size.name+': pressing the small picture shows the plan');
 assert.ok(swapped.plan>=vp.height*0.4&&swapped.picture<120,size.name+': the plan takes the picture\'s place');
 await G.press(page,size,'#guestIntroSwap');
 assert.equal(await page.evaluate(()=>document.querySelector('.guest-intro-gallery').dataset.main),'picture');
 assert.equal(await page.locator('#guestIntro').count(),1,size.name+': swapping keeps the landing open');
}

// A visitor who has a project on this device: the landing shows once, its second
// action opens the project (no walk through the example), and the next visit
// opens straight on the project.
async function ownProject(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const first=await G.openGuest(context,ORIGIN,'?guest=1');
 // Their own model: the example with another name, no longer the example.
 await first.page.evaluate(()=>{const model=window.ACS.exportModel();model.meta={...model.meta,name:'مشروعي'};delete model.meta.acs_apartment;window.ACS.setModel(model);});
 assert.equal((await first.page.evaluate(()=>window.ACS.persistence.save('GUEST_TEST'))).ok,true);
 await first.page.close();
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 await page.locator('#guestIntro').waitFor({state:'visible'});
 assert.match(await page.locator('#acsGuestStatus').textContent(),/استُعيد/);
 assert.equal((await page.locator('#guestIntroSample').textContent()).trim(),'متابعة مشروعي',size.name+': the second action opens the visitor\'s own project');
 await G.press(page,size,'#guestIntroSample');
 await page.locator('#guestIntro').waitFor({state:'detached'});
 await page.waitForTimeout(400);
 assert.equal(await page.evaluate(()=>document.getElementById('walkHUD').classList.contains('on')),false,size.name+': no walk through the example over the visitor\'s project');
 await page.close();
 const next=await G.openGuest(context,ORIGIN,'',{landing:true});
 assert.equal(await next.page.locator('#guestIntro').count(),0,size.name+': with a project, the landing is shown once: the next visit opens on the project');
 assert.match(await next.page.locator('#acsGuestStatus').textContent(),/استُعيد/);
 errors.push(...next.errors);
 assert.deepEqual([...first.errors,...errors],[]);assert.deepEqual(backend,[],'no backend request');
 await context.close();
}

// The engine's demo building as the page still carries it. It was the visitor
// page's example before the apartment sample; a device that saved it then has it
// with the roof of that time (a parapet and a tank room).
function engineDemo(){
 const source=fs.readFileSync(path.join(__dirname,'../../public/app/ui/workspace-ui-wiring.js'),'utf8');
 const start=source.indexOf('const EXAMPLE = {'),end=source.indexOf('\n};',start);
 assert.ok(start>0&&end>start,'the engine demo is in the page');
 const demo=Function('return '+source.slice(start+'const EXAMPLE = '.length,end+2))();
 demo.levels.push({index:demo.levels.length,name:'السطح',template:'roof'});
 demo.floors.roof={rooms:[{id:'parapet',rect:[0.2,0.2,demo.site.w-0.4,demo.site.d-0.4],wall_h:1.4},{id:'tanks',rect:[1,1,4,3]}]};
 return demo;
}

// What the device holds is saved as an earlier visit left it; then the visitor comes
// back to «/». {hint} is what that visit recorded: «1» a project, «0» the example.
async function returning(browser,size,change,hint){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const first=await G.openGuest(context,ORIGIN,'?guest=1');
 const fresh=await first.page.evaluate(()=>JSON.stringify(window.ACS.exportModel()));
 await first.page.evaluate(change);
 assert.equal((await first.page.evaluate(()=>window.ACS.persistence.save('GUEST_TEST'))).ok,true);
 await first.page.evaluate(value=>localStorage.setItem('acs_guest_has_project_v2',value),hint);
 await first.page.close();
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 await page.locator('#guestIntro').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner').dataset.recovery==='complete');
 const seen=await page.evaluate(()=>({second:document.querySelector('#guestIntroSample').textContent.trim(),
  status:document.getElementById('acsGuestStatus').textContent,model:JSON.stringify(window.ACS.exportModel()),
  hint:localStorage.getItem('acs_guest_has_project_v2')}));
 return {context,page,seen,fresh,errors:[...first.errors,...errors],backend};
}

async function engineDemoDraft(browser,size){
 // The owner's phone: the engine's demo, saved as a draft and counted as a project.
 const demo=engineDemo();
 let visit=await returning(browser,size,`window.ACS.setModel(${JSON.stringify(demo)})`,'1');
 assert.equal(visit.seen.second,'تجوّل في المثال',size.name+': the old demo is not offered as the visitor\'s project');
 assert.equal(visit.seen.model,visit.fresh,size.name+': today\'s example stays behind the landing');
 assert.match(visit.seen.status,/عمارة تجريبية/);assert.doesNotMatch(visit.seen.status,/استُعيد/);
 assert.equal(visit.seen.hint,'0');
 // Told by its ground storey or by its name on its plot; the example and a visitor's own model are not it.
 const told=await visit.page.evaluate(demo=>{
  const is=window.ACS.isEngineDemo,named=structuredClone(demo),moved=structuredClone(demo),own=structuredClone(demo);
  named.floors.ground.rooms[0].rect[2]+=0.5;
  moved.meta={};
  own.meta={name:'مشروعي'};own.floors.ground.rooms.pop();
  return [is(demo),is(named),is(moved),is(own),is(window.ACS.exportModel()),is(null)];
 },demo);
 assert.deepEqual(told,[true,true,true,false,false,false]);
 await G.press(visit.page,size,'#guestIntroSample');
 await visit.page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'));
 // The page saves today's example over it by itself, as on any first visit.
 await visit.page.waitForFunction(()=>/^محفوظ/.test(document.getElementById('guestSaveStatus').textContent),null,{timeout:20000});
 await visit.page.close();
 // The next visit is a visitor with no project.
 const next=await G.openGuest(visit.context,ORIGIN,'',{landing:true});
 await next.page.locator('#guestIntro').waitFor({state:'visible'});
 await next.page.waitForFunction(()=>document.getElementById('acsGuestBanner').dataset.recovery==='complete');
 assert.equal((await next.page.locator('#guestIntroSample').textContent()).trim(),'تجوّل في المثال');
 assert.equal(await next.page.evaluate(()=>JSON.stringify(window.ACS.exportModel())),visit.fresh);
 assert.deepEqual([...visit.errors,...next.errors],[]);assert.deepEqual(visit.backend,[],'no backend request');
 await visit.context.close();
 // An apartment sample that differs from today's may hold the visitor's changes: it comes
 // back, whatever the last visit recorded.
 const changed=`(()=>{const model=window.ACS.exportModel();model.floors.level_0.rooms[0].wall_color='#bfab91';window.ACS.setModel(model);})()`;
 for(const hint of ['0','1']){
  visit=await returning(browser,size,changed,hint);
  assert.equal(visit.seen.second,'متابعة مشروعي',size.name+': a sample that differs from today\'s comes back (hint '+hint+')');
  assert.notEqual(visit.seen.model,visit.fresh);assert.match(visit.seen.status,/استُعيد/);
  assert.deepEqual(visit.errors,[]);
  await visit.context.close();
 }
}

// A list of rooms as the generator's removed general path drew it: the rooms in a row on
// every storey above a lobby nobody asked for.
function rowOfBoxes(){
 const rooms=[['مجلس',5,4],['غرفة_نوم',4,4],['مطبخ',3,4],['حمام',2,3]];
 let x=1;
 const typical=rooms.map(([id,w,d])=>{const room={id,rect:[x,1,w,d],doors:[{edge:'N',offset:w/2,width:0.9,height:2.1,material:'wood'}],windows:[],points:[],furniture:[]};x+=w+0.4;return room;});
 return {site:{w:30,d:25},floor_height:3.2,wall_h:3.0,wall_t:0.15,
  levels:[{index:0,name:'الأرضي',template:'ground'},{index:1,name:'الأول',template:'typical'},{index:2,name:'الثاني',template:'typical'},{index:3,name:'الثالث',template:'typical'}],
  floors:{ground:{rooms:[{id:'lobby',rect:[11,1,8,7],doors:[{edge:'N',offset:4,width:2.5,height:2.5,material:'glass'}]}]},typical:{rooms:typical}},
  meta:{type:'residential',source:'local'}};
}

// The browser of someone who used the page before the launch: the draft that version
// saved, where that version saved it, and its marks of a visitor who has a project.
async function beforeTheLaunch(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const first=await G.openGuest(context,ORIGIN,'?guest=1');
 const fresh=await first.page.evaluate(()=>JSON.stringify(window.ACS.exportModel()));
 const record=await first.page.evaluate(model=>window.ACS.persistence.encode(
  {contract:'acs-local-project-payload/1',project_id:'default',current_revision:null,model,request_text:'',notes:[],generation_in_flight:false},
  {now:Date.now()-86400000,origin:'AUTOSAVE'}).record,rowOfBoxes());
 await first.page.close();
 // Written from a plain file of the same site: this browser never opened the launch's page.
 const plain=await context.newPage();
 await plain.goto(ORIGIN+'/showcase/villa-plan-preview.svg');
 await plain.evaluate(record=>new Promise((resolve,reject)=>{
  const gone=indexedDB.deleteDatabase('acs_guest_project_v2');
  gone.onerror=()=>reject(gone.error);
  gone.onsuccess=()=>{
   const opening=indexedDB.open('acs_guest_project_v1',2);
   opening.onupgradeneeded=()=>{const db=opening.result;
    db.createObjectStore('records',{keyPath:'record_id'});db.createObjectStore('meta');db.createObjectStore('design_versions',{keyPath:'record_id'});};
   opening.onerror=()=>reject(opening.error);
   opening.onsuccess=()=>{const db=opening.result,tx=db.transaction(['records','meta'],'readwrite');
    tx.objectStore('records').put(record);tx.objectStore('meta').put(record.record_id,'pointer');
    tx.oncomplete=()=>{db.close();localStorage.clear();localStorage.setItem('acs_intro_seen_v2','1');localStorage.setItem('acs_guest_has_project','1');resolve();};
    tx.onerror=()=>reject(tx.error);};
  };
 }),record);
 await plain.close();
 const saved=record.record_id;
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 await page.locator('#guestIntro').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner').dataset.recovery==='complete');
 assert.equal((await page.locator('#guestIntroSample').textContent()).trim(),'تجوّل في المثال',size.name+': a draft of a version before the launch is not the visitor\'s project');
 assert.equal(await page.evaluate(()=>JSON.stringify(window.ACS.exportModel())),fresh,size.name+': the launch\'s example is behind the landing');
 const status=await page.locator('#acsGuestStatus').textContent();
 assert.match(status,/عمارة تجريبية/);assert.doesNotMatch(status,/استُعيد/);
 assert.equal(await page.evaluate(()=>window.ACS_AUTH.storageScope()),'acs_guest_project_v2');
 // The page saves the example where the launch reads; the old draft is where it was.
 await G.press(page,size,'#guestIntroClose');
 await page.waitForFunction(()=>/^محفوظ/.test(document.getElementById('guestSaveStatus').textContent),null,{timeout:20000});
 const kept=await page.evaluate(()=>new Promise((resolve,reject)=>{
  const opening=indexedDB.open('acs_guest_project_v1');
  opening.onerror=()=>reject(opening.error);
  opening.onsuccess=()=>{const db=opening.result,all=db.transaction('records').objectStore('records').getAll();
   all.onsuccess=()=>{db.close();resolve(all.result.map(row=>row.record_id));};all.onerror=()=>reject(all.error);};
 }));
 assert.deepEqual(kept,[saved],size.name+': the old draft is neither read nor removed');
 // Its own list of projects names the launch's project only.
 const listed=await page.evaluate(async()=>{const {listGuestProjects}=await import('/app/ui/guest-projects.mjs');
  return (await listGuestProjects(window.ACS,window.ACS_AUTH.storageScope())).rows.map(row=>row.scope);});
 assert.deepEqual(listed,['acs_guest_project_v2']);
 assert.deepEqual([...first.errors,...errors],[]);assert.deepEqual(backend,[],'no backend request');
 await context.close();
}

async function run(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 const intro=page.locator('#guestIntro');
 await intro.waitFor({state:'visible'});
 assert.equal(await page.locator('#guestIntroTitle').textContent(),'صِف مبناك بكلماتك، ونصمّمه لك');
 const text=await intro.textContent();
 for(const words of ['مخطط كل دور','ثلاثي الأبعاد','مجاني خلال الإطلاق التجريبي','مكتب هندسي مرخّص'])
  assert.ok(text.includes(words),size.name+': the card says '+words);
 assert.equal(await page.locator('#guestIntroStart').getAttribute('href'),'/?signin=1');
 // «دخول» is in the bar wherever the labels still fit beside it (always on a
 // desktop); otherwise it stays in «•••». It never cuts a label.
 if(!size.isMobile)assert.equal(await page.locator('#guestSigninTop').isVisible(),true,size.name+': «دخول» is visible without opening «•••»');
 if(await page.locator('#guestSigninTop').isVisible())assert.deepEqual(await cutLabels(page),[],size.name+': «دخول» cuts no label');
 assert.equal(await page.locator('#guestSigninTop').getAttribute('href'),'/?signin=1');
 assert.equal(await page.locator('#guestSignin').getAttribute('href'),'/?signin=1','sign-in is always in «•••»');
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,size.name+': no sideways scroll');
 const box=await intro.boundingBox(),vp=page.viewportSize();
 assert.ok(box.y>=0&&box.y+box.height<=vp.height&&box.x>=0&&box.x+box.width<=vp.width,size.name+': the card fits the screen');
 await showcase(page,size,vp);
 await G.press(page,size,'#guestIntroSample');
 await intro.waitFor({state:'detached'});
 // The untouched example is saved like any draft; it does not count as a project.
 assert.equal((await page.evaluate(()=>window.ACS.persistence.save('GUEST_TEST'))).ok,true);
 // Left once, it stays away for the rest of this tab's visit: a reload returns to the model.
 await page.reload();
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
 assert.equal(await intro.count(),0,size.name+': a reload in the same visit returns to the model');
 await page.close();
 // The next visit (a new tab) of a visitor with no project of their own lands on it again.
 const again=await G.openGuest(context,ORIGIN,'',{landing:true});
 await again.page.locator('#guestIntro').waitFor({state:'visible'});
 assert.match(await again.page.locator('#acsGuestStatus').textContent(),/عمارة تجريبية/,size.name+': the saved example behind the landing is named as the example, not as a restored project');
 assert.equal((await again.page.locator('#guestIntroSample').textContent()).trim(),'تجوّل في المثال',size.name+': a visitor with no project lands on the showcase again');
 assert.deepEqual(again.errors,[]);
 await again.page.close();
 // A fresh visitor who leaves it: touching the model beside the card on a
 // desktop; on a phone the landing is the whole page, so by its ✕.
 const fresh=await G.guestContext(browser,size,ORIGIN);
 const second=await G.openGuest(fresh.context,ORIGIN,'',{landing:true});
 await second.page.locator('#guestIntro').waitFor({state:'visible'});
 if(size.isMobile)await G.press(second.page,size,'#guestIntroClose');
 else await G.tapAt(second.page,size,Math.round(vp.width/2),60);
 await second.page.locator('#guestIntro').waitFor({state:'detached'});
 await ownProject(browser,size);
 await engineDemoDraft(browser,size);
 await beforeTheLaunch(browser,size);
 // Our own links open without it; intro=1 previews it.
 const other=await G.guestContext(browser,size,ORIGIN);
 const linked=await G.openGuest(other.context,ORIGIN,'?guest=1');
 assert.equal(await linked.page.locator('#guestIntro').count(),0,size.name+': ?guest=1 opens straight in');
 const preview=await G.openGuest(other.context,ORIGIN,'?guest=1&intro=1',{landing:true});
 await preview.page.locator('#guestIntro').waitFor({state:'visible'});
 await keyboard(preview.page,size);
 assert.deepEqual([...errors,...second.errors,...linked.errors,...preview.errors],[]);
 assert.deepEqual([...backend,...fresh.backend,...other.backend],[],'no backend request');
 await Promise.all([context.close(),fresh.context.close(),other.context.close()]);
 console.log('PASS '+size.name+': the landing shows the near-real picture with its plan and what ACS does; a visitor with a project sees it once, the old demo of the engine is not one, and a browser of before the launch starts as new; «دخول» is in view; the keyboard reaches the card first');
}

async function widths(browser){
 // At every phone width «دخول» shows only where no label is cut beside it, with
 // whatever font this machine has; the cut labels are never more than without it.
 const shown=[];
 for(const width of [320,360,375,393,412,430]){
  const size={name:'w'+width,viewport:{width,height:800},isMobile:true,hasTouch:true};
  const {context}=await G.guestContext(browser,size,ORIGIN);
  const {page}=await G.openGuest(context,ORIGIN,'?guest=1');
  const visible=await page.locator('#guestSigninTop').isVisible();
  if(visible){shown.push(width);assert.deepEqual(await cutLabels(page),[],width+'px: «دخول» cuts no label');}
  const before=await cutLabels(page);
  await page.locator('#guestSigninTop').evaluate(n=>{n.hidden=true;});
  assert.deepEqual(await cutLabels(page),before,width+'px: «دخول» never cuts a label that fits without it');
  const height=await page.locator('#acsGuestBanner').evaluate(n=>n.getBoundingClientRect().height);
  assert.ok(height<80,width+'px: the bar stays under 80px ('+height+')');
  await context.close();
 }
 console.log('PASS 320-430px: «دخول» shows where it fits ('+shown.join(', ')+' px) and never cuts a label');
}

async function shapes(browser){
 // A phone on its side has the figure beside the words, and both actions need no
 // scrolling; an upright tablet has the two figures across the top at a size
 // worth looking at, with the words below.
 const box=(page,selector)=>page.locator(selector).evaluate(n=>{const r=n.getBoundingClientRect();return{x:r.x,y:r.y,width:r.width,height:r.height,bottom:r.bottom,right:r.right};});
 for(const viewport of [{width:740,height:360},{width:667,height:375}]){
  const name=viewport.width+'×'+viewport.height;
  const {context}=await G.guestContext(browser,{name,viewport,isMobile:true,hasTouch:true},ORIGIN);
  const {page}=await G.openGuest(context,ORIGIN,'',{landing:true});
  await page.locator('#guestIntro').waitFor({state:'visible'});
  const gallery=await box(page,'.guest-intro-gallery'),text=await box(page,'.guest-intro-text');
  assert.ok(gallery.height>=viewport.height-1&&gallery.width>=viewport.width*.38,name+': the picture stands the full height of the page');
  assert.ok(text.x>=gallery.right-1||text.right<=gallery.x+1,name+': the words stand beside the picture');
  for(const id of ['#guestIntroStart','#guestIntroSample']){
   const b=await box(page,id);
   assert.ok(b.y>=0&&b.bottom<=viewport.height&&b.height>=44,name+': '+id+' is in view without scrolling');
  }
  assert.equal(await page.locator('#guestIntro').evaluate(n=>n.scrollHeight<=n.clientHeight+1),true,name+': nothing is below the fold');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,name+': no sideways scroll');
  await context.close();
 }
 for(const viewport of [{width:834,height:1112},{width:1024,height:1366}]){
  const name=viewport.width+'×'+viewport.height;
  const {context}=await G.guestContext(browser,{name,viewport,isMobile:true,hasTouch:true},ORIGIN);
  const {page}=await G.openGuest(context,ORIGIN,'',{landing:true});
  await page.locator('#guestIntro').waitFor({state:'visible'});
  const card=await box(page,'#guestIntro'),picture=await box(page,'.guest-intro-picture img'),plan=await box(page,'.guest-intro-plan img'),text=await box(page,'.guest-intro-text');
  assert.ok(picture.height>=480&&plan.height>=480,name+': both figures are at a size worth looking at ('+Math.round(picture.height)+', '+Math.round(plan.height)+')');
  assert.ok(Math.abs(picture.y-plan.y)<4&&text.y>=Math.max(picture.bottom,plan.bottom),name+': the figures stand side by side above the words');
  assert.ok(card.y>=0&&card.bottom<=viewport.height,name+': the landing fits the page');
  assert.equal(await page.locator('#guestIntro').evaluate(n=>n.scrollHeight<=n.clientHeight+1),true,name+': nothing is below the fold');
  await context.close();
 }
 console.log('PASS a phone on its side and an upright tablet: the figures and both actions are in view');
}

function head(){
 const html=fs.readFileSync(path.join(G.PUB,'index.html'),'utf8');
 for(const tag of ['name="description"','property="og:title"','property="og:description"','property="og:image"','name="twitter:card"'])
  assert.ok(html.includes(tag),'index.html has '+tag);
 const image=/property="og:image" content="https:\/\/[^/"]+(\/[^"]+)"/.exec(html)[1];
 const bytes=fs.readFileSync(path.join(G.PUB,image));
 assert.ok(bytes[0]===0xff&&bytes[1]===0xd8&&bytes.length<300*1024,'the share image is a JPEG under 300 KB');
 console.log('PASS the page has a description and a share image');
}

// The showcase files are served as they are: plain pictures a phone can load,
// and drawings with nothing in them that runs or calls another site.
function files(){
 const dir=path.join(G.PUB,'showcase');
 for(const [name,limit] of [['villa-aerial-640.jpg',120],['villa-aerial-1080.jpg',260]]){
  const bytes=fs.readFileSync(path.join(dir,name));
  assert.ok(bytes[0]===0xff&&bytes[1]===0xd8&&bytes.length<limit*1024,name+' is a JPEG under '+limit+' KB ('+bytes.length+')');
 }
 for(const name of ['villa-plan.svg','villa-plan-preview.svg']){
  const svg=fs.readFileSync(path.join(dir,name),'utf8');
  assert.ok(svg.length<150*1024,name+' is under 150 KB');
  assert.equal(/<script|<image|<foreignObject|\son[a-z]+\s*=|href\s*=\s*["']\s*(?:https?:|\/\/|javascript:)/i.test(svg),false,name+' holds nothing that runs or calls out');
  assert.ok(svg.includes('مخطط الدور الأرضي')&&svg.includes('الفناء')&&svg.includes('مسبح'),name+' is the villa\'s ground plan');
 }
 const sheet=fs.readFileSync(path.join(dir,'villa-plan.svg'),'utf8');
 assert.ok(sheet.includes('ليست للتنفيذ')&&sheet.includes('NOT FOR CONSTRUCTION'),'the full sheet keeps its concept-only stamp');
 assert.equal(/نقل مخطط المالك|owner_plan_|فراغ غير مسمى/.test(sheet),false,'the sheet carries no working note of the source project');
 console.log('PASS the showcase picture and plan are plain files of a size a phone can load');
}

(async()=>{
 head();
 files();
 const browser=await PW.launch();
 try{
  for(const size of G.SIZES)await run(browser,size);
  await shapes(browser);
  await widths(browser);
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1);});
