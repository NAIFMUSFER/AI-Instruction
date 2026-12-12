'use strict';
// Launch test round 3 (2026-12-06), L3-17 and L3-20: the visitor's «العرض» tab and the
// desktop side panel spoke to developers and engineers («⬇ GLB للأنريل»، «IndexedDB»،
// «Meta Quest»، «الزرّان A و B»، «هذا اللسان هو صاحب المشروع»، «إنارة MEP (تمثيل)»،
// part counts «جدران 997»، «سلالم افتراضية… وصلة بين مستويات… مناسيب معلنة»).
// The shipped page on a production-like origin with the real CSP, the sample building
// a visitor first sees; every backend request is aborted.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const {SIZES,guestContext,openGuest,showResidential}=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-visitor-words.test';
const LATIN=/[A-Za-z]/;

async function run(){
 const browser=await PW.launch();let passed=0;const failed=[];
 const check=async(name,body)=>{try{await body();passed++;console.log('PASS: '+name);}catch(error){failed.push(name);console.log('FAIL: '+name+' — '+String(error?.message||error).split('\n')[0].slice(0,500));}};
 try{
  const size=SIZES.find(s=>s.name==='desktop');
  const {context}=await guestContext(browser,size,ORIGIN);
  const {page,errors}=await openGuest(context,ORIGIN);
  // The residential building: its light points, stair and roof notes are what the words are about.
  await showResidential(page);

  await page.locator('#acsTabShow').click();
  await page.locator('#acsPanelShow').waitFor({state:'visible'});
  const show=await page.evaluate(()=>({
   text:document.getElementById('acsPanelShow').innerText,
   vr:document.getElementById('vrState').innerText,
   tabs:document.getElementById('acsTabState').innerText,
   titles:['bGlb','bJson','acsA11yOpen'].map(id=>document.getElementById(id).title)}));

  await check('L3-17: the «العرض» tab has no English and no developer words',async()=>{
   const latin=[...new Set(show.text.match(/[A-Za-z][A-Za-z ]*/g)||[])];
   assert.deepEqual(latin,[],'visible Latin text in the tab: '+JSON.stringify(latin));
   for(const word of ['أنريل','IndexedDB','اللسان','لسان','الزرّان','البديل النصّي'])
    assert.ok(!show.text.includes(word),'«'+word+'» is not shown to a visitor');
   for(const title of show.titles)assert.doesNotMatch(title,LATIN,'a button\'s hint is Arabic: '+title);
  });
  await check('L3-17: the exports, the headset and the saving window are said plainly',async()=>{
   assert.ok(show.text.includes('⬇ ملف المجسّم ثلاثي الأبعاد')&&show.text.includes('⬇ ملف بيانات المشروع'),'the two files by what they hold');
   assert.ok(show.text.includes('زرّا اليد اليمنى لتغيير الدور'),'the headset\'s buttons by the hand that holds them');
   assert.ok(show.vr.includes('ميتا كويست')&&!LATIN.test(show.vr),'the headset named in Arabic letters: '+show.vr);
   assert.match(show.tabs,/^هذه النافذة هي التي تحفظ تعديلات المشروع/,'the window, not «اللسان»: '+show.tabs);
   assert.ok(show.text.includes('وصف المبنى نصًّا')&&show.text.includes('ألوان نقاط الخدمات في المجسّم'));
  });

  await page.locator('#acsTabModel').click();
  await page.locator('#layers .lay').first().waitFor({state:'visible'});
  const model=await page.evaluate(()=>({
   layers:[...document.querySelectorAll('#layers .lay')].map(row=>row.innerText.trim()),
   counts:document.querySelectorAll('#layers .ct').length,
   roof:document.getElementById('localRoofDisclosure')?.innerText||'',
   stairs:document.getElementById('localStairsDisclosure')?.innerText||''}));

  await check('L3-20: the layers are named in plain Arabic, without part counts',async()=>{
   assert.ok(model.layers.length>=4,'the sample has its layer rows: '+JSON.stringify(model.layers));
   for(const name of model.layers)assert.doesNotMatch(name,/[A-Za-z]|\d/,'a layer row in plain words: '+name);
   assert.equal(model.counts,0,'no part counts for a visitor');
   assert.ok(model.layers.includes('جدران')&&model.layers.includes('نقاط الإنارة (توضيحية)'),JSON.stringify(model.layers));
  });
  await check('L3-20: the roof and stair notes speak to the visitor',async()=>{
   assert.ok(model.roof&&model.stairs,'the sample building has its roof and stair notes');
   for(const text of [model.roof,model.stairs])
    for(const word of ['ضمن النموذج','المعلنة','معلنة','الخلوص','وصلة بين مستويات','مناسيب','بمسارين'])
     assert.ok(!text.includes(word),'«'+word+'» in: '+text);
   assert.match(model.stairs,/^الدرج مرسوم بين الأدوار بمقاسات افتراضية/,model.stairs);
   assert.match(model.roof,/للعرض/,model.roof);
  });

  await check('the page raised no error',async()=>{assert.deepEqual(errors,[]);});
  await context.close();

  // Audit SLC-11: where the browser offers a headset (VR) and the room model (AR), a word on the
  // room around and the model's scale stands above the buttons that start them.
  {
   const {context:xrContext}=await guestContext(browser,size,ORIGIN);
   await xrContext.addInitScript(()=>{
    const fake={isSessionSupported:async()=>true,requestSession:async()=>{throw new DOMException('No device in this test','NotSupportedError');}};
    if(navigator.xr)Object.assign(navigator.xr,fake);
    else Object.defineProperty(Navigator.prototype,'xr',{configurable:true,get:()=>({...fake,addEventListener(){},removeEventListener(){}})});
   });
   const {page:xrPage,errors:xrErrors}=await openGuest(xrContext,ORIGIN);
   await xrPage.locator('#acsTabShow').click();
   await xrPage.locator('#vrbox button').nth(1).waitFor({state:'attached'});
   const box=await xrPage.evaluate(()=>[...document.getElementById('vrbox').children].map(node=>({tag:node.tagName,id:node.id,text:node.textContent})));
   await check('SLC-11: the headset panel says to mind the room and that the model is for viewing, before its buttons',async()=>{
    const care=box.findIndex(node=>node.id==='vrCare');
    assert.ok(care>0,'the notice is in the headset panel: '+JSON.stringify(box));
    assert.equal(box[care].text,'انتبه لمحيطك أثناء التجوّل؛ المجسّم للعرض فقط وأبعاده تقريبية.');
    const buttons=box.map((node,i)=>node.tag==='BUTTON'?i:-1).filter(i=>i>=0);
    assert.equal(buttons.length,2,'the VR and AR buttons: '+JSON.stringify(box));
    assert.ok(buttons.every(i=>i>care),'the notice comes before both buttons');
    assert.equal(box.filter(node=>node.id==='vrCare').length,1,'said once');
   });
   // Three's XR buttons write ENTER VR / START AR when the browser answers; the page says them in Arabic.
   await xrPage.waitForFunction(()=>[...document.querySelectorAll('#vrbox button')].every(b=>!/[A-Z]{2}/.test(b.textContent)),null,{timeout:5000}).catch(()=>{});
   const words=await xrPage.evaluate(()=>[...document.querySelectorAll('#vrbox button')].map(b=>b.textContent));
   await check('the headset and room-model buttons speak Arabic, not three\'s English words',async()=>{
    assert.deepEqual(words,['ادخل بالنظارة','🏠 ماكيت في غرفتك'],JSON.stringify(words));
   });
   await check('SLC-11: the page with a headset raised no error',async()=>{assert.deepEqual(xrErrors,[]);});
   await xrContext.close();
  }
 }finally{await browser.close();}
 console.log('VISITOR PANEL WORDS: '+passed+' passed, '+failed.length+' failed');
 if(failed.length){console.log('FAILED: '+failed.join(' | '));process.exitCode=1;}
}
run().catch(error=>{console.error(error);process.exit(1);});
