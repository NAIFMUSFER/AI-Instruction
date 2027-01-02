'use strict';
// Owner 2026-12-08: «تعطيني روابط كاملة للجوال تطبيق والموقع». Until the stores
// (developer accounts are the owner's to buy), the phone app is the site itself
// installed on the home screen (a PWA). Served like production (real CSP, every
// backend request aborted):
//  - the manifest names the app, opens «/» full screen, and lists real 192 and 512
//    icons (one maskable) of the sizes it states; the apple-touch icon is 180 px;
//  - the studio page links the manifest, the icons and the theme colour; Chromium
//    reads the manifest without an error and finds the page installable;
//  - Netlify serves the manifest with its own type, and the CSP allows it;
//  - /install/ explains the steps for iPhone, Android and a computer, marks the
//    reader's own device first, offers one-tap install only where the browser
//    offers it, and says so once it is installed; it runs under the real CSP;
//  - the visitor landing and the sign-in card link to /install/.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const TOML=fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(TOML)[1];
const ORIGIN='https://acs-pwa.test';
const MIME={'.jpg':'image/jpeg','.png':'image/png','.svg':'image/svg+xml','.html':'text/html','.js':'text/javascript',
 '.mjs':'text/javascript','.css':'text/css','.json':'application/json','.webmanifest':'application/manifest+json'};
const IPHONE='Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1';
const ANDROID='Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36';

function pngSize(rel){
 const b=fs.readFileSync(path.join(PUB,rel.replace(/^\//,'')));
 assert.equal(b.toString('latin1',1,4),'PNG',rel+' is a PNG');
 return [b.readUInt32BE(16),b.readUInt32BE(20)];
}
async function context(browser,options={}){
 const ctx=await browser.newContext(options);
 ctx.setDefaultTimeout(30000);
 const backend=[];
 await ctx.route('**/*',async route=>{
  const url=new URL(route.request().url());
  if(url.origin!==ORIGIN||/^\/(?:v1|auth|rest|functions)(?:\/|$)/.test(url.pathname)){backend.push(url.href);return route.abort();}
  let rel=url.pathname==='/'?'/index.html':url.pathname;
  if(rel.endsWith('/'))rel+='index.html';
  const file=path.resolve(PUB,'.'+rel);
  if(!file.startsWith(PUB+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
  return route.fulfill({status:200,headers:{'content-type':MIME[path.extname(file)]||'application/octet-stream',
   'content-security-policy':CSP,'x-content-type-options':'nosniff'},body:fs.readFileSync(file)});
 });
 return ctx;
}
function watch(page){
 const errors=[];
 page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
 page.on('pageerror',e=>errors.push(String(e)));
 return errors;
}

(async()=>{
 // ---- the files -------------------------------------------------------------
 const manifest=JSON.parse(fs.readFileSync(path.join(PUB,'manifest.webmanifest'),'utf8'));
 assert.equal(manifest.short_name,'ACS Cube');
 assert.ok(/ACS/.test(manifest.name)&&manifest.lang==='ar'&&manifest.dir==='rtl','an Arabic, right-to-left app named ACS');
 assert.equal(manifest.start_url,'/');assert.equal(manifest.scope,'/');assert.equal(manifest.display,'standalone');
 assert.match(manifest.theme_color,/^#[0-9a-f]{6}$/i);assert.match(manifest.background_color,/^#[0-9a-f]{6}$/i);
 const sizes=new Set();
 for(const icon of manifest.icons){
  const [w,h]=pngSize(icon.src);
  assert.equal(icon.sizes,w+'x'+h,icon.src+' is the size it states');
  assert.equal(icon.type,'image/png');
  sizes.add(icon.sizes+' '+icon.purpose);
 }
 for(const want of ['192x192 any','512x512 any','512x512 maskable'])assert.ok(sizes.has(want),'the manifest lists a '+want+' icon');
 assert.deepEqual(pngSize('/icons/apple-touch-icon.png'),[180,180]);
 assert.deepEqual(pngSize('/icons/favicon-32.png'),[32,32]);
 const index=fs.readFileSync(path.join(PUB,'index.html'),'utf8');
 for(const tag of ['<link rel="manifest" href="/manifest.webmanifest" />','<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png" />',
  '<meta name="theme-color" content="'+manifest.theme_color+'" />','<link rel="icon" type="image/png" sizes="32x32" href="/icons/favicon-32.png" />'])
  assert.ok(index.includes(tag),'the studio page carries '+tag);
 assert.match(CSP,/manifest-src 'self'/,'the CSP lets the page read its manifest');
 const block=TOML.split("for = '/manifest.webmanifest'")[1];
 assert.ok(block&&/Content-Type = "application\/manifest\+json/.test(block.split('[[headers]]')[0]),'Netlify serves the manifest with its own type');

 const browser=await PW.launch();
 try{
  // ---- the studio page: Chromium reads the manifest and may install it -------
  {
   const ctx=await context(browser,{viewport:{width:393,height:852},isMobile:true,hasTouch:true,userAgent:ANDROID});
   const page=await ctx.newPage();const errors=watch(page);
   await page.goto(ORIGIN+'/?intro=1');
   await page.locator('#guestIntro').waitFor({state:'visible'});
   const cdp=await ctx.newCDPSession(page);
   const read=await cdp.send('Page.getAppManifest');
   assert.equal(read.url,ORIGIN+'/manifest.webmanifest');
   assert.deepEqual(read.errors,[],'Chromium reads the manifest without an error');
   const install=await cdp.send('Page.getInstallabilityErrors');
   // A test browser is a private window on a test origin; those two are about the
   // harness. Anything else (no manifest, no suitable icon, no start URL…) fails.
   const harness=new Set(['in-incognito','not-from-secure-origin']);
   assert.deepEqual(install.installabilityErrors.map(e=>e.errorId).filter(id=>!harness.has(id)),[],'Chromium finds the studio installable');
   const link=page.locator('#guestIntroInstall');
   assert.ok(await link.isVisible(),'the landing shows «ثبّت ACS على جوالك كتطبيق»');
   assert.equal(await link.getAttribute('href'),'/install/');
   // FM-5: the landing is drawn before the studio. The skip links point into the
   // studio, so they join the Tab order once it is there, ahead of the card.
   await page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
   const stops=[];
   for(let i=0;i<6;i++){await page.keyboard.press('Tab');stops.push(await page.evaluate(()=>document.activeElement.id||document.activeElement.className));}
   assert.deepEqual(stops,['acs-skip','acs-skip','guestIntroClose','guestIntroBrief','guestIntroTry','guestIntroStart'],'the landing keeps its first Tab stops');
   await link.tap();
   await page.waitForURL(ORIGIN+'/install/');
   await page.locator('h1').waitFor();
   assert.deepEqual(errors.filter(e=>!/net::ERR_FAILED|Failed to load resource/.test(e)),[],'no error on the landing or the install page');
   await ctx.close();
  }
  // ---- the sign-in card links to it too --------------------------------------
  {
   const ctx=await context(browser,{viewport:{width:1440,height:900}});
   const page=await ctx.newPage();
   await page.goto(ORIGIN+'/?signin=1');
   const link=page.locator('#login .auth-privacy a[href="/install/"]');
   await link.waitFor({state:'visible'});
   assert.equal((await link.textContent()).trim(),'ثبّت التطبيق على جوالك');
   await ctx.close();
  }
  // ---- /install/ on each kind of device ---------------------------------------
  for(const [name,options,mine] of [
   ['iPhone',{viewport:{width:393,height:852},isMobile:true,hasTouch:true,userAgent:IPHONE},'os-ios'],
   ['Android',{viewport:{width:393,height:852},isMobile:true,hasTouch:true,userAgent:ANDROID},'os-android'],
   ['computer',{viewport:{width:1440,height:900}},'os-desktop'],
  ]){
   const ctx=await context(browser,options);
   const page=await ctx.newPage();const errors=watch(page);
   await page.goto(ORIGIN+'/install/');
   await page.locator('h1').waitFor();
   const seen=await page.evaluate(()=>{
    const cards=[...document.querySelectorAll('section.card')].filter(s=>s.offsetParent);
    const first=cards.sort((a,b)=>a.getBoundingClientRect().top-b.getBoundingClientRect().top)[0];
    return {first:first&&first.className,badges:[...document.querySelectorAll('.mine')].filter(b=>b.offsetParent).map(b=>b.closest('section').className),
     oneTap:document.getElementById('oneTap').hidden,installed:document.getElementById('installed').hidden,
     wide:document.documentElement.scrollWidth>innerWidth,inline:document.querySelectorAll('[style]').length,
     icon:document.querySelector('.app-icon').naturalWidth};
   });
   assert.ok(seen.first.includes(mine),name+': the reader\'s own device comes first ('+seen.first+')');
   assert.deepEqual(seen.badges.map(c=>c.split(' ').find(x=>x.startsWith('os-'))),[mine],name+': only his own device is marked «جهازك»');
   assert.equal(seen.oneTap,true,name+': no install button until the browser offers one');
   assert.equal(seen.installed,true,name+': not said to be installed');
   assert.equal(seen.wide,false,name+': nothing wider than the screen');
   assert.equal(seen.inline,0,name+': no inline style (style-src \'self\')');
   assert.equal(seen.icon,192,name+': the app icon shows');
   if(name==='Android'){
    // The browser offers the install: the button shows, asks once, and the page says it is done.
    await page.evaluate(()=>{
     window.__asked=0;
     const offer=new Event('beforeinstallprompt',{cancelable:true});
     offer.prompt=()=>{window.__asked++;return Promise.resolve();};
     offer.userChoice=Promise.resolve({outcome:'accepted',platform:'web'});
     window.dispatchEvent(offer);
    });
    await page.locator('#installBtn').waitFor({state:'visible'});
    await page.locator('#installBtn').tap();
    await page.locator('#installed').waitFor({state:'visible'});
    assert.equal(await page.evaluate(()=>window.__asked),1,'the browser\'s own install question is asked once');
    assert.equal(await page.locator('#oneTap').isHidden(),true,'the button goes once installed');
   }
   assert.deepEqual(errors,[],name+': no console error under the real CSP');
   await ctx.close();
  }
 }finally{await browser.close();}
 console.log('PASS test_pwa_install: manifest + icons read by Chromium and installable; /install/ steps for iPhone, Android and a computer; links from the landing and the sign-in card');
})().catch(e=>{console.error(e);process.exit(1);});
