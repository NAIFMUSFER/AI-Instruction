'use strict';
// The visitor's first sample (owner 2026-12-11, IMG_1070: «في البدايه ما ابغى المبنى هذا والمخطط
// حقه، ما يجذب المستخدم جاي بدون مواقف وأحواش وسور خارجي او مسبح او غيره»), in a real browser
// served like production (real CSP, every backend request aborted), on a phone and on a desktop:
//  - a fresh visitor meets the villa: the bar names it, its line gives the plot and what stands
//    on it (pool, two parking spaces, boundary wall), and it is seen from above, its site drawn;
//  - the site stands in the scene, never in the model, and the furnished show is there;
//  - the plan draws the same site: plot, wall, gates, pool, cars and trees, at the plot's size;
//  - a tap on a room's floor names that room;
//  - a residential sample saved untouched on this device (the page's old first sample) opens on
//    the villa, not on the old block; the apartment's own link still opens the apartment;
//  - no page error, no backend request.
// ACS_VILLA_SHOTS=<folder> keeps a picture of each size there.
const assert=require('node:assert/strict');
const path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-villa.test';
const SHOTS=process.env.ACS_VILLA_SHOTS?path.resolve(process.env.ACS_VILLA_SHOTS):null;
// Final audit 524 (X-1): the line says the drawn floor is the ground floor and where the bedrooms are.
const FACTS='الأرض 25 × 36 م · الدور الأرضي فقط، وغرف النوم في الدور العلوي الذي لم يُرسم · مسبح · موقفان · سور';

async function run(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN);
 // The bar and its line.
 await page.waitForFunction(()=>document.getElementById('status')?.textContent==='فيلا تجريبية');
 assert.equal((await page.locator('#guestFacts').textContent()).trim(),FACTS,size.name+': the villa line names its plot and site');
 const model=await page.evaluate(()=>window.ACS.exportModel());
 assert.equal(model.meta.acs_sample.kind,'villa');
 assert.deepEqual([model.site.w,model.site.d,model.site.boundary_wall],[25,36,true]);
 // Seen from above, its site drawn in the scene and kept out of the model and its export.
 await page.waitForFunction(()=>window.ACS.guestViewState().mode==='aerial');
 const site=await page.evaluate(()=>window.ACS.siteState());
 assert.ok(site.shown&&site.wall>0&&site.gates===3&&site.pools===1&&site.cars===2&&site.trees>0&&site.surfaces>0,size.name+': the site is drawn '+JSON.stringify(site));
 const inModel=await page.evaluate(async()=>{
  const {model}=await import('/app/ui/workspace-ui-wiring.js');
  let n=0;model.traverse(o=>{if(/^PQ_SITE/.test(o.name||''))n++;});return n;
 });
 assert.equal(inModel,0,size.name+': the site stands beside the model, not in it');
 assert.ok(!JSON.stringify(await page.evaluate(()=>window.ACS.exportModel())).includes('PQ_SITE'));
 await page.waitForFunction(()=>{const s=window.ACS.stagingState?.();return s&&s.ready&&!s.pending&&s.pieces>0;},null,{timeout:60000});
 if(SHOTS)await page.screenshot({path:path.join(SHOTS,'villa-'+size.name+'-aerial.png')});

 // The plan draws the same site at the plot's size.
 await G.press(page,size,'#guestPlan');
 await page.locator('#guestPlanDialog[open] svg').waitFor();
 const plan=await page.evaluate(()=>{
  const svg=document.querySelector('#guestPlanViewport svg');
  return {plot:[svg.dataset.plotWidthM,svg.dataset.plotDepthM],kinds:[...new Set([...svg.querySelectorAll('[data-site-kind]')].map(n=>n.dataset.siteKind))].sort()};
 });
 assert.deepEqual(plan.plot,['25','36'],size.name+': the plan is drawn on the plot');
 for(const kind of ['boundary_wall','gate','pool','car'])assert.ok(plan.kinds.includes(kind),size.name+': the plan draws '+kind+' '+JSON.stringify(plan.kinds));
 assert.ok(plan.kinds.includes('tree')||plan.kinds.includes('palm'),size.name+': the plan draws the planting');
 if(SHOTS)await page.locator('#guestPlanDialog').screenshot({path:path.join(SHOTS,'villa-'+size.name+'-plan.png')});
 await page.locator('#guestPlanClose').click();
 await page.locator('#guestPlanDialog').waitFor({state:'hidden'});

 // A tap on a room's floor names that room.
 await G.press(page,size,'#guestViewToggle');
 await page.waitForFunction(()=>window.ACS.guestViewState().mode==='cutaway');
 const point=await G.roomPoint(page);assert.ok(point,size.name+': a room is under the pointer');
 await G.tapAt(page,size,point.x,point.y);
 await page.locator('#guestRoomCard').waitFor({state:'visible'});
 const tapped=await page.evaluate(()=>document.getElementById('guestRoomName').textContent.trim());
 const names=model.floors[model.levels[0].template].rooms.map(room=>room.name);
 assert.ok(names.includes(tapped),size.name+': the card names a villa room: '+tapped);

 // The old first sample, saved untouched on this device, opens on the villa.
 await G.showResidential(page);
 const saved=await page.evaluate(()=>window.ACS.persistence.save('VILLA_BOOT_TEST'));
 assert.equal(saved.ok,true);
 await page.reload();
 await page.waitForFunction(()=>window.ACS?.guestWorkspace&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
 await G.leaveLanding(page);
 await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_sample?.kind==='villa'&&document.getElementById('status')?.textContent==='فيلا تجريبية');
 // So does the villa as it was before its driver's room opened to the street (owner 2026-12-25).
 const outside=()=>page.evaluate(()=>window.ACS.exportModel().floors.level_0.rooms.find(r=>r.id==='level_0_driver_way').doors.find(d=>d.to==='outside').edge);
 await page.evaluate(()=>window.ACS.setModel(window.ACS.sampleCopy('villa',true)));
 assert.equal(await outside(),'E');
 assert.equal((await page.evaluate(()=>window.ACS.persistence.save('VILLA_BEFORE_TEST'))).ok,true);
 await page.reload();
 await page.waitForFunction(()=>window.ACS?.guestWorkspace&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
 await G.leaveLanding(page);
 await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_sample?.kind==='villa'&&document.getElementById('status')?.textContent==='فيلا تجريبية');
 assert.equal(await outside(),'S',size.name+': an untouched example saved before the change opens as it is today');
 // And the apartment as it was before its dining table left the way to the kitchen (31 December).
 const table=()=>page.evaluate(()=>window.ACS.exportModel().floors.level_0.rooms.find(r=>r.id==='level_0_west_dining'||r.id==='west_dining').objects.find(o=>o.kind==='dining').rot);
 await page.evaluate(()=>window.ACS.setModel(window.ACS.sampleCopy('apartment',true)));
 assert.equal(await table(),0);
 assert.equal((await page.evaluate(()=>window.ACS.persistence.save('APARTMENT_BEFORE_TEST'))).ok,true);
 await page.reload();
 await page.waitForFunction(()=>window.ACS?.guestWorkspace&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
 await G.leaveLanding(page);
 await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_sample?.kind==='villa'&&document.getElementById('status')?.textContent==='فيلا تجريبية');
 // The apartment's own link keeps the apartment.
 const example=await context.newPage();example.on('pageerror',e=>errors.push(e.message));
 await example.goto(ORIGIN+'/?guest=1&example=apartment-20x25');
 await example.waitForFunction(()=>window.ACS?.guestWorkspace&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
 await G.leaveLanding(example);
 await example.waitForFunction(()=>Boolean(window.ACS.exportModel()?.meta?.acs_apartment)&&document.getElementById('status')?.textContent==='عمارة تجريبية');

 assert.deepEqual(errors,[],size.name+': no page error');
 assert.deepEqual(backend,[],size.name+': no backend request');
 await context.close();
 console.log('PASS '+size.name+': the villa opens first with its site, plan, room taps and the old sample replaced');
}

(async()=>{
 const browser=await PW.launch();
 try{for(const size of G.SIZES)await run(browser,size);}
 finally{await browser.close();}
 console.log('GUEST VILLA BOOT: PASS');
})().catch(error=>{console.error(error);process.exit(1);});
