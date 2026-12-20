'use strict';
// Review 13: a visitor at «/» whose browser cannot run the 3D reaches the design this
// browser saved for them (the default scope the WebGL studio saves to), in the
// simplified studio, and can download it. With nothing saved, «/» still shows the plan
// sheet, and checking for a saved design creates no database.
// Run: node tests/remediation/test_guest_default_scope_fallback.cjs (real Chromium, WebGL off)
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const {serve,origin}=require('./test_public_apartment_journey.cjs');
const brief='أبغى عمارة عرض المبنى ٢٠ متر وعمقه ٢٥ متر، ثلاثة أدوار شاملة الأرضي، شقتين في كل دور';
const DEFAULT='acs_guest_project_v2';

async function run(){
  const browser=await PW.launch({args:['--disable-webgl']});
  try{
    // 1. A design saved under the default scope. The simplified studio of a new project
    //    draws and saves one; its records are copied, as they are, to the default scope.
    const denied=[],errors=[];
    const context=await browser.newContext({viewport:{width:1440,height:900},serviceWorkers:'block',acceptDownloads:true});
    await serve(context,denied);
    const page=await context.newPage();
    page.on('pageerror',error=>errors.push(error.name+': '+error.message));
    page.setDefaultTimeout(60000);
    await page.goto(origin+'/?guest=1&new=1');
    await page.locator('#guestSoftwareStudio[data-recovery="complete"]').waitFor();
    await page.locator('#descText').fill(brief);
    await page.locator('#guestSoftwareSubmit').click();
    await page.locator('#guestConfirmDraw').click();
    await page.waitForFunction(()=>document.getElementById('guestSaveStatus').textContent==='محفوظ على هذا الجهاز');
    const model=await page.evaluate(()=>window.ACS.exportModel());
    assert.equal(model.meta.acs_apartment.units_total,6);
    await page.evaluate(async target=>{
      const req=r=>new Promise((ok,no)=>{r.onsuccess=()=>ok(r.result);r.onerror=()=>no(r.error);});
      const src=await req(indexedDB.open(window.ACS_AUTH.storageScope()));
      const rows=await req(src.transaction('records').objectStore('records').getAll());
      const pointer=await req(src.transaction('meta').objectStore('meta').get('pointer'));
      src.close();
      const open=indexedDB.open(target,2);
      open.onupgradeneeded=()=>{const db=open.result;
        for(const name of ['records','design_versions'])db.createObjectStore(name,{keyPath:'record_id'});
        db.createObjectStore('meta');};
      const db=await req(open);
      const tx=db.transaction(['records','meta'],'readwrite');
      for(const row of rows)tx.objectStore('records').put(row);
      tx.objectStore('meta').put(pointer,'pointer');
      await new Promise((ok,no)=>{tx.oncomplete=ok;tx.onerror=()=>no(tx.error);});
      db.close();
    },DEFAULT);

    // 2. «/» without WebGL opens that design in the simplified studio.
    const home=await context.newPage();
    home.on('pageerror',error=>errors.push(error.name+': '+error.message));
    home.setDefaultTimeout(60000);
    await home.goto(origin+'/');
    await home.locator('#guestSoftwareStudio[data-recovery="complete"]').waitFor();
    assert.equal(await home.evaluate(()=>window.ACS_AUTH.storageScope()),DEFAULT);
    assert.equal((await home.locator('#guestSaveStatus').textContent()).trim(),'استُعيد المشروع من هذا الجهاز');
    assert.deepEqual(await home.evaluate(()=>window.ACS.exportModel()),model,'the saved design, exactly');
    assert.equal(await home.locator('#acsGuestFallback').count(),0,'the plan sheet gives way to the visitor\'s design');
    assert.equal(await home.locator('#guestIntro').count(),0,'FM-5: so does the landing drawn with the page');
    assert.ok(await home.locator('#guestSoftwareResult').isVisible());
    const [file]=await Promise.all([home.waitForEvent('download'),home.locator('#guestExport').click()]);
    assert.deepEqual(JSON.parse(require('node:fs').readFileSync(await file.path(),'utf8')),model,'and downloadable');
    assert.deepEqual(denied,[]);assert.deepEqual(errors,[]);
    await context.close();

    // 3. Nothing saved: «/» shows the plan sheet, and the check created no database.
    const fresh=await browser.newContext({viewport:{width:1440,height:900},serviceWorkers:'block'});
    const denied2=[],errors2=[];
    await serve(fresh,denied2);
    const blank=await fresh.newPage();
    blank.on('pageerror',error=>errors2.push(error.name+': '+error.message));
    blank.setDefaultTimeout(60000);
    await blank.goto(origin+'/');
    const sheetTitle=blank.locator('#acsGuestFallback #guestFallbackTitle');
    await sheetTitle.waitFor({state:'attached'});
    assert.equal(await sheetTitle.isVisible(),false,'the first visit still shows the welcome');
    await blank.locator('#guestIntroClose').click();
    await sheetTitle.waitFor({state:'visible'});
    assert.equal(await blank.locator('#guestSoftwareStudio').count(),0);
    assert.ok(!(await blank.evaluate(async()=>(await indexedDB.databases()).map(row=>row.name))).includes(DEFAULT),
      'looking for a saved design does not create one');
    assert.deepEqual(denied2,[]);assert.deepEqual(errors2,[]);
    await fresh.close();
    console.log('PASS without WebGL, «/» opens the design this browser saved under the default scope, downloadable; with none, the plan sheet.');
  }finally{
    await browser.close();
  }
}
if(require.main===module)run().catch(error=>{console.error(error);process.exitCode=1;});
