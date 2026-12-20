'use strict';
// Launch test 2026-12-02: on a phone the visitor's landing showed the schematic
// fallback card («…غير متاحة في هذا العرض البديل» and «إعادة محاولة العرض») for
// about 3 s while the 3D was simply still loading, as though it had failed. Served
// like production (real CSP, every backend request aborted), with three.js slowed:
//  - a 3 s load shows a short loading card, never the fallback's words or retry;
//  - a load still not done after the delay shows the schematic, as before, and the
//    3D replaces it when it opens;
//  - a browser without WebGL still gets the schematic and says why
//    (test_guest_workspace.cjs walks that page through).
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-landing-wait.test';
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(G.ROOT,'netlify.toml'),'utf8'))[1];
const MIME={'.jpg':'image/jpeg','.svg':'image/svg+xml','.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
const PHONE={viewport:{width:393,height:852},isMobile:true,hasTouch:true};
// Round 4, E: the schematic's note no longer says generation is unavailable (a local draft
// can still be drawn); its two ways on («مسودة مبسطة على جهازك — بدون حساب», «التصميم
// بالذكاء الاصطناعي — بعد تسجيل مجاني») are the schematic's own words now.
const FALLBACK_WORDS=/مسودة مبسطة على جهازك|بعد تسجيل مجاني|إعادة محاولة العرض|تعذّر/;

async function landing(browser,{slowMs,noWebGL=false}){
 const context=await browser.newContext(PHONE);
 if(noWebGL)await context.addInitScript(()=>{const original=HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext=function(kind,...args){return /webgl/i.test(kind)?null:original.call(this,kind,...args);};});
 await context.route('**/*',async route=>{
  const url=new URL(route.request().url());
  if(url.origin!==ORIGIN||/^\/(?:v1|auth|rest|functions)(?:\/|$)/.test(url.pathname))return route.abort();
  const file=path.resolve(G.PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
  if(!file.startsWith(G.PUB+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
  if(/three\.module/.test(url.pathname))await new Promise(resolve=>setTimeout(resolve,slowMs));
  return route.fulfill({status:200,headers:{'content-type':MIME[path.extname(file)]||'application/octet-stream','content-security-policy':CSP,'x-content-type-options':'nosniff'},body:fs.readFileSync(file)});
 });
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const seen=[];const t0=Date.now();
 // Inspect the studio directly. Its text is hidden behind a first-visit welcome.
 page.goto(ORIGIN+'/?guest=1').catch(()=>{});
 // What a visitor sees, every 200 ms, until the 3D studio is open.
 for(;;){
  const now=await page.evaluate(()=>{const card=document.getElementById('acsGuestFallback');
   return {ready:!!window.ACS?.guestWorkspaceReady&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',
    state:card?.dataset.engineState||null,text:card?card.innerText.replace(/\s+/g,' '):'',busy:card?.getAttribute('aria-busy')||null};}).catch(()=>null);
  if(now){seen.push({...now,at:Date.now()-t0});if(now.ready||now.state==='unavailable')break;}
  assert.ok(Date.now()-t0<60000,'the studio did not open: '+JSON.stringify(seen.slice(-3)));
  await page.waitForTimeout(200);
 }
 await context.close();
 return {seen,errors};
}

(async()=>{
 const browser=await PW.launch();
 try{
  // A phone that takes 3 s for three.js: a loading card, and never the fallback's words.
  {
   const {seen,errors}=await landing(browser,{slowMs:3000});
   const covered=seen.filter(s=>s.text);
   assert.ok(covered.length>=5,'the wait was observed: '+JSON.stringify(seen.slice(0,3)));
   assert.ok(covered.every(s=>s.state==='loading'),'only the loading card shows while the 3D loads: '+JSON.stringify(covered.find(s=>s.state!=='loading')));
   assert.ok(covered.every(s=>!FALLBACK_WORDS.test(s.text)),'no fallback or retry wording while it loads: '+JSON.stringify(covered.find(s=>FALLBACK_WORDS.test(s.text))));
   assert.match(covered[0].text,/جارٍ فتح المجسّم ثلاثي الأبعاد/);
   assert.equal(covered[0].busy,'true');
   assert.equal(seen.at(-1).ready,true,'the 3D studio opens');
   assert.deepEqual(errors,[]);
   console.log('PASS a 3 s load on a phone shows a loading card, not the fallback, then the 3D');
  }
  // Still loading after the delay: the schematic to read meanwhile, then the 3D.
  {
   // Within the page's own 12 s watchdog (engine-guard.js), past the 8 s delay.
   const {seen,errors}=await landing(browser,{slowMs:9500});
   const schematic=seen.find(s=>s.state==='waiting');
   assert.ok(schematic,'a slow load shows the schematic: '+JSON.stringify(seen.at(-1)));
   assert.ok(schematic.at>=7000,'only after the delay ('+schematic.at+' ms)');
   assert.match(schematic.text,/جارٍ تجهيز العرض ثلاثي الأبعاد/,'and says the 3D is still coming');
   assert.equal(seen.at(-1).ready,true,'the 3D replaces it when it opens');
   assert.deepEqual(errors,[]);
   console.log('PASS a load still not done after the delay shows the schematic, and the 3D replaces it');
  }
  // Final audit FM (2026-12-08): past the 12 s watchdog, as on a slow phone (the studio opened
  // at about 18 s), the 3D is still said to be coming, never to have failed, and then opens.
  {
   const {seen,errors}=await landing(browser,{slowMs:15000});
   assert.ok(seen.some(s=>s.at>=13000&&s.state==='waiting'),'still waiting past 12 s: '+JSON.stringify(seen.at(-1)));
   const said=seen.find(s=>s.state==='unavailable'||/تعذّر/.test(s.text));
   assert.equal(said,undefined,'a slow 3D is not said to have failed: '+JSON.stringify(said));
   assert.equal(seen.at(-1).ready,true,'the 3D opens');
   assert.deepEqual(errors,[]);
   console.log('PASS a 3D still loading past the 12 s watchdog is said to be coming, not to have failed, and opens');
  }
  // Launch test 2026-12-02: the sign-in page was branded «استوديو البناء» alone; the
  // landing, the workspace and the files said ACS. Review 2026-12-08 (FM-14): one name
  // everywhere, «ACS Cube · استوديو البناء».
  {
   const context=await browser.newContext(PHONE);
   await context.route('**/*',async route=>{
    const url=new URL(route.request().url());
    if(url.origin!==ORIGIN||/^\/(?:v1|auth|rest|functions)(?:\/|$)/.test(url.pathname))return route.abort();
    const file=path.resolve(G.PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
    if(!file.startsWith(G.PUB+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({status:200,headers:{'content-type':MIME[path.extname(file)]||'application/octet-stream','content-security-policy':CSP},body:fs.readFileSync(file)});
   });
   const page=await context.newPage();
   await page.goto(ORIGIN+'/?signin=1');
   await page.locator('#login .auth-brand').waitFor({state:'visible'});
   assert.equal((await page.locator('#login .auth-brand').innerText()).trim(),'ACS Cube · استوديو البناء','the sign-in page says the product\'s one name');
   assert.doesNotMatch(await page.locator('#login').innerText(),/استوديو التصميم/);
   await context.close();
   console.log('PASS the sign-in page is branded «ACS Cube · استوديو البناء»');
  }
  // No WebGL: the schematic at once, saying the 3D cannot run here.
  {
   const {seen}=await landing(browser,{slowMs:0,noWebGL:true});
   const failed=seen.at(-1);
   assert.equal(failed.state,'unavailable');
   assert.match(failed.text,/تعذّر تشغيل العرض ثلاثي الأبعاد/);
   assert.ok(failed.at<7000,'a failure is said without waiting for the delay ('+failed.at+' ms)');
   console.log('PASS without WebGL the schematic comes at once and says why');
  }
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
