'use strict';
// Launch test 2026-12-02 (A-11): the visitor's «مستودع تجريبي» plan named its
// zones by their ids («qc_inspection», «bulk_pallet_A», «envelope»…), in the
// drawing, in «أسماء الفراغات المرقّمة» and in the room list. Served like
// production (real CSP, every backend request aborted), at phone and desktop
// size: every name the visitor reads on the plan is Arabic, the hall around the
// zones is not named over them, and a tapped zone is named in Arabic too.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-warehouse-plan.test';

async function run(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN,'?guest=1');
 await G.press(page,size,'#guestStart');
 await G.press(page,size,'#guestWarehouse');
 await page.waitForFunction(()=>window.ACS.exportModel()?.site?.w===120&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete');
 assert.match(await page.locator('#acsGuestStatus').textContent(),/مستودع تجريبي/);
 await G.press(page,size,'#guestPlan');
 await page.locator('#guestPlanDialog[open] svg').waitFor();
 const read=await page.evaluate(()=>({
  drawing:[...document.querySelectorAll('#guestPlanViewport svg text')].map(n=>n.textContent.trim()).filter(Boolean),
  titles:[...document.querySelectorAll('#guestPlanViewport [data-room-key] title')].map(n=>n.textContent),
  key:document.querySelector('#guestPlanKey p')?.textContent||'',
  rooms:[...document.querySelectorAll('#guestPlanRoom option')].map(o=>o.textContent).slice(1),
  floors:[...document.querySelectorAll('#guestPlanFloor option')].map(o=>o.textContent),
  site:window.ACS.siteState(),facts:document.getElementById('guestFacts').textContent,
  wallCount:document.querySelectorAll('#guestPlanViewport [data-site-kind=boundary_wall]').length,
  gateCount:document.querySelectorAll('#guestPlanViewport [data-site-kind=gate]').length,
 }));
 // Launch round 3 (L3-20): the plan's storey list said «صالة التشغيل» while the tour said
 // «الدور الأرضي»; the storey has one name.
 assert.equal(read.floors[0],'الدور الأرضي',size.name+': the storey is the ground floor: '+read.floors.join(' / '));
 const latin=/[A-Za-z]/;
 assert.ok(read.rooms.length>=30,size.name+': the zones are listed ('+read.rooms.length+')');
 for(const [where,list] of [['drawing',read.drawing],['titles',read.titles],['rooms',read.rooms],['key',[read.key]]])
  for(const text of list)assert.doesNotMatch(text,latin,size.name+': '+where+' is Arabic: «'+text+'»');
 for(const name of ['فحص الجودة','تخزين البالتات','أرصفة الاستلام','أرصفة الصادر','مكتب المخزون'])
  assert.ok(read.rooms.some(r=>r.includes(name)),size.name+': «'+name+'» is in the room list');
 // The hall holds every zone: it comes last and is not named over them.
 assert.match(read.rooms.at(-1),/صالة المستودع/,size.name+': the hall around the zones is listed last');
 assert.ok(!read.drawing.includes('صالة المستودع'),size.name+': the hall is not named over the zones');
 // Round 5: «القياس العام بين حدود شبكة الفراغات» meant nothing to an owner; the overall
 // size says what it measures, in plain words.
 assert.ok(read.site.shown&&read.site.wall>0&&read.site.gates>0,'warehouse has a gated perimeter');
 assert.deepEqual([read.wallCount,read.gateCount],[read.site.wall,read.site.gates],'sheet and 3D show the same perimeter');
 assert.match(read.facts,/صالة التشغيل 112 × 56 م.*أرض افتراضية للمثال 120 × 80 م/);
 assert.ok(read.drawing.includes('الأرض 120 م')&&read.drawing.includes('الأرض 80 م'));
 assert.ok(read.drawing.includes('القياس العام: حدود الأرض · امتداد البناء 112 × 56 م'),size.name+': the overall size in plain words: '+read.drawing.filter(t=>t.includes('القياس')).join(' / '));
 assert.ok(!read.drawing.some(t=>t.includes('شبكة')),size.name+': no «شبكة الفراغات» on the plan');
 // Round 5: the visitor's plan was saved «apartment-floor-0.svg», a warehouse's too. It is
 // named for the warehouse and its floor, as the signed-in sheets are (ui/file-names.mjs):
 // on this desktop Linux runner the Latin name «ACS-mstuda-…-L0.svg»; where the browser
 // keeps Arabic, «ACS-مستودع-…-مخطط-الدور-الأرضي.svg» (test_arabic_download_names_browser.cjs).
 const [plan]=await Promise.all([page.waitForEvent('download'),G.press(page,size,'#guestPlanDownload')]);
 assert.match(plan.suggestedFilename(),/^ACS-mstuda(?:-[a-z0-9]+)*-L0\.svg$/,size.name+': the warehouse plan is named for the warehouse and its floor: '+plan.suggestedFilename());
 assert.doesNotMatch(plan.suggestedFilename(),/apartment/i,size.name+': a warehouse plan never says «apartment»');
 assert.equal(await plan.failure(),null);
 // The same sheet as a picture, which any phone opens (audit 25 Dec 2026).
 const [shot]=await Promise.all([page.waitForEvent('download'),G.press(page,size,'#guestPlanPicture')]);
 const png=require('node:fs').readFileSync(await shot.path());
 assert.equal(shot.suggestedFilename(),plan.suggestedFilename().replace(/svg$/,'png'));
 assert.equal(png.subarray(0,8).toString('hex'),'89504e470d0a1a0a');assert.equal(png.readUInt32BE(16),2400,'wide enough to read the sizes');
 assert.ok(png.length>60000&&png.readUInt32BE(20)>1200,size.name+': the picture is drawn: '+png.length+' '+png.readUInt32BE(20));
 if(process.env.SHOT)require('node:fs').copyFileSync(await shot.path(),process.env.SHOT+'/plan-picture-'+size.name+'.png');
 if(process.env.ACS_R5_SHOTS)await page.locator('#guestPlanDialog').screenshot({path:require('node:path').join(process.env.ACS_R5_SHOTS,'warehouse-plan-'+size.name+'.png')});
 await page.locator('#guestPlanRoom').selectOption({index:3});
 const chosen=await page.locator('#guestPlanDetails').textContent();
 assert.doesNotMatch(chosen,latin,size.name+': a chosen zone is named in Arabic');
 assert.doesNotMatch(chosen,/شبكة/,size.name+': a chosen zone\'s size is said in plain words: '+chosen);
 assert.deepEqual(errors,[]);assert.deepEqual(backend,[],'no backend request');
 await context.close();
 console.log('PASS '+size.name+': the example warehouse plan names every zone in Arabic');
}

(async()=>{
 const browser=await PW.launch();
 try{for(const size of G.SIZES)await run(browser,size);}
 finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
