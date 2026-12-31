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

// `lose(path,opened)`: true when that request is answered 502, as one file was on the live site (31 Dec
// 2026); `opened` counts the times the page was opened. `press`: then press that button and wait for the 3D.
// `hold`: stay until that many ms after the last opening and read the card again; `alsoError`: a script error of something else.
async function landing(browser,{slowMs=0,noWebGL=false,lose=()=>false,query='/?guest=1',hold=0,alsoError=false,press=''}){
 const context=await browser.newContext(PHONE);let opened=0,t1=0;
 if(noWebGL)await context.addInitScript(()=>{const original=HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext=function(kind,...args){return /webgl/i.test(kind)?null:original.call(this,kind,...args);};});
 await context.route('**/*',async route=>{
  const url=new URL(route.request().url());
  if(url.origin!==ORIGIN||/^\/(?:v1|auth|rest|functions)(?:\/|$)/.test(url.pathname))return route.abort();
  if(url.pathname==='/'){opened++;t1=Date.now();}
  const file=path.resolve(G.PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
  if(!file.startsWith(G.PUB+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
  if(lose(url.pathname,opened))return route.fulfill({status:502,headers:{'content-type':'text/html'},body:'bad gateway'});
  if(/three\.module/.test(url.pathname))await new Promise(resolve=>setTimeout(resolve,slowMs));
  return route.fulfill({status:200,headers:{'content-type':MIME[path.extname(file)]||'application/octet-stream','content-security-policy':CSP,'x-content-type-options':'nosniff'},body:fs.readFileSync(file)});
 });
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const seen=[];const t0=Date.now();
 // Inspect the studio directly. Its text is hidden behind a first-visit welcome.
 page.goto(ORIGIN+query).catch(()=>{});
 // What a visitor sees, every 200 ms, until the 3D studio is open.
 for(;;){
  const now=await page.evaluate(()=>{const card=document.getElementById('acsGuestFallback');
   const simple=document.getElementById('guestSoftwareStudio');
   if(simple)return {simple:true,text:simple.innerText.replace(/\s+/g,' '),again:!!document.getElementById('guestSoftwareAgain')};
   return {ready:!!window.ACS?.guestWorkspaceReady&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',
    state:card?.dataset.engineState||null,text:card?card.innerText.replace(/\s+/g,' '):'',busy:card?.getAttribute('aria-busy')||null};}).catch(()=>null);
  if(now){seen.push({...now,at:Date.now()-t0});if(now.ready||now.simple||now.state==='unavailable')break;}
  assert.ok(Date.now()-t0<60000,'the studio did not open: '+JSON.stringify(seen.slice(-3)));
  await page.waitForTimeout(200);
 }
 if(seen.at(-1).again){
  // once he writes, the offer to reload goes: a reload would lose his words
  await page.locator('#descText').fill('عمارة سكنية');
  seen.at(-1).stays=await page.locator('#guestSoftwareLost').count();
 }
 if(alsoError)await page.evaluate(()=>{setTimeout(()=>{throw new Error('something else');},0);});
 if(hold){await page.waitForTimeout(Math.max(0,hold-(Date.now()-t1)));seen.at(-1).later=await page.locator('#acsGuestFallbackStatus').innerText();}
 let pressed=false;
 if(press){
  await page.locator(press).click();
  pressed=await page.waitForFunction(()=>!!window.ACS?.guestWorkspaceReady&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000,polling:200}).then(()=>true,()=>false);
 }
 await context.close();
 return {seen,errors,opened,pressed};
}

// Whether this browser fetches a module again after its import() failed on the same page.
async function fetchesAgain(browser){
 const page=await browser.newPage();let asked=0;
 await page.route('**/*',route=>/leaf\.mjs/.test(route.request().url())?(++asked===1?route.fulfill({status:502,body:''}):route.fulfill({status:200,headers:{'content-type':'text/javascript'},body:'export const ok=1;'})):route.fulfill({status:200,headers:{'content-type':'text/html'},body:'<p></p>'}));
 await page.goto(ORIGIN+'/');
 const got=await page.evaluate(async()=>{for(let i=0;i<2;i++)try{await import('/leaf.mjs');return true;}catch{}return false;});
 await page.close();return got;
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
   // Past the page's 12 s and 45 s timers, which only guess: the reason first given stands.
   const {seen}=await landing(browser,{slowMs:0,noWebGL:true,hold:47000});
   const failed=seen.at(-1);
   assert.equal(failed.state,'unavailable');
   assert.match(failed.text,/تعذّر تشغيل العرض ثلاثي الأبعاد في هذا المتصفح/);
   assert.doesNotMatch(failed.text,/الاتصال/,'and does not blame the connection');
   assert.ok(failed.at<7000,'a failure is said without waiting for the delay ('+failed.at+' ms)');
   assert.match(failed.later,/في هذا المتصفح/,'and still says so later: '+failed.later);
   console.log('PASS without WebGL the schematic comes at once and says why, and keeps saying it');
  }
  // One file of the 3D lost on the way (answered 502). A browser that fetches a failed module again opens
  // the 3D with nothing said; one that remembers the failure (Chrome 151) says it is the connection. In
  // both, his own press on the button opens the 3D, and the page never opens again by itself.
  const FILE='/app/render/surface-patterns.mjs',GONE=/لم تصل كل ملفات[^.]*والسبب غالبًا من الاتصال بالإنترنت/,THIS_BROWSER=/هذا المتصفح|جرّب متصفحًا/;
  {
   let asked=0;
   const again=await fetchesAgain(browser),{seen,opened}=await landing(browser,{lose:path=>path===FILE&&++asked===1});
   assert.equal(opened,1,'the page is not opened again by itself');
   if(again){
    assert.equal(seen.at(-1).ready,true,'the 3D opens: '+JSON.stringify(seen.at(-1)));
    const said=seen.find(s=>s.state==='unavailable'||/تعذّر|لم تصل/.test(s.text));
    assert.equal(said,undefined,'and nothing says it failed: '+JSON.stringify(said));
   }else assert.match(seen.at(-1).text,GONE);
   console.log('PASS one lost file: '+(again?'asked for again and the 3D opens':'this browser asks once a page, so the connection is named'));
  }
  {
   const {seen,opened,pressed}=await landing(browser,{lose:(path,times)=>path===FILE&&times===1,press:'#guestFallbackReload'});
   assert.match(seen.at(-1).text,GONE);
   assert.equal(opened,2,'opened again by his press alone');assert.equal(pressed,true,'and the 3D opens');
   console.log('PASS a file lost for as long as the page is open: the button opens the 3D');
  }
  // It never arrives: the connection is named, not the browser; the way to try again is there.
  for(const [name,lost] of [['a file of the 3D',FILE],['a file of the page itself','/app/core/journey.mjs']]){
   const {seen,opened}=await landing(browser,{lose:path=>path===lost,hold:14000,alsoError:true});
   assert.equal(opened,1,name+': the page is not opened again by itself');
   const failed=seen.at(-1);
   assert.equal(failed.state,'unavailable',name+': '+JSON.stringify(failed));
   assert.match(failed.later,GONE,name+', still past 12 s with an error of something else: '+failed.later);
   assert.match(failed.text,GONE,name);assert.doesNotMatch(failed.text,THIS_BROWSER,name);
   assert.match(failed.text,/إعادة محاولة العرض/,name);
   assert.ok(failed.at<30000,name+' is said without waiting for the 45 s limit ('+failed.at+' ms)');
   console.log('PASS '+name+' that never arrives is said to be the connection, not the browser');
  }
  // The visitor's own project: the simplified studio still opens, and says why it is the simple one.
  {
   const {seen}=await landing(browser,{lose:path=>path===FILE,query:'/?guest=1&new=1'});
   const simple=seen.at(-1);
   assert.equal(simple.simple,true,JSON.stringify(simple));
   assert.match(simple.text,GONE);assert.equal(simple.again,true,'with a way to try again');
   assert.equal(simple.stays,0,'which goes once he writes');
   const none=(await landing(browser,{noWebGL:true,query:'/?guest=1&new=1'})).seen.at(-1);
   assert.equal(none.simple,true,JSON.stringify(none));
   assert.doesNotMatch(none.text,/الاتصال بالإنترنت/,'a browser without WebGL is not told it is the connection');
   assert.equal(none.again,false);
   console.log('PASS his own project opens in the simplified studio, which says why only when files were lost');
  }
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
