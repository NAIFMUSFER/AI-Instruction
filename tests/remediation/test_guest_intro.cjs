'use strict';
// Audit 2026-11-29 (UXF-01): a first visit opened straight into the sample
// building, with no word on what ACS does and no visible way to sign up. Served
// like production (real CSP, every backend request aborted), at phone and
// desktop size:
//  - «/» on a first visit says what ACS delivers, that it is free during the
//    beta and concept-only, with «ابدأ مجانًا» to sign-in and «تجوّل في المثال»;
//  - it is said once: closing it, or touching the model, keeps it closed;
//  - our own links (?guest=1, examples) open without it; «intro=1» previews it;
//  - «دخول» is visible in the bar at every phone width, and no label is cut;
//  - the keyboard reaches «ابدأ مجانًا» right after the skip links, and Escape
//    hands focus on to the project bar (review 2026-11-30 #28);
//  - the page carries a description and a share image.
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

async function run(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN,'');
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
 assert.ok(box.y+box.height<=vp.height&&box.x>=0&&box.x+box.width<=vp.width,size.name+': the card fits the screen');
 await G.press(page,size,'#guestIntroSample');
 await intro.waitFor({state:'detached'});
 await page.reload();
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
 assert.equal(await intro.count(),0,size.name+': said once on this device');
 await page.close();
 // A fresh visitor who starts using the model: the card goes by itself.
 const fresh=await G.guestContext(browser,size,ORIGIN);
 const second=await G.openGuest(fresh.context,ORIGIN,'');
 await second.page.locator('#guestIntro').waitFor({state:'visible'});
 await G.tapAt(second.page,size,Math.round(vp.width/2),Math.round(vp.height*0.32));
 await second.page.locator('#guestIntro').waitFor({state:'detached'});
 // Our own links open without it; intro=1 previews it.
 const other=await G.guestContext(browser,size,ORIGIN);
 const linked=await G.openGuest(other.context,ORIGIN,'?guest=1');
 assert.equal(await linked.page.locator('#guestIntro').count(),0,size.name+': ?guest=1 opens straight in');
 const preview=await G.openGuest(other.context,ORIGIN,'?guest=1&intro=1');
 await preview.page.locator('#guestIntro').waitFor({state:'visible'});
 await keyboard(preview.page,size);
 assert.deepEqual([...errors,...second.errors,...linked.errors,...preview.errors],[]);
 assert.deepEqual([...backend,...fresh.backend,...other.backend],[],'no backend request');
 await Promise.all([context.close(),fresh.context.close(),other.context.close()]);
 console.log('PASS '+size.name+': first visit says what ACS does, once; touching the model closes it; «دخول» is in view; the keyboard reaches the card first');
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

function head(){
 const html=fs.readFileSync(path.join(G.PUB,'index.html'),'utf8');
 for(const tag of ['name="description"','property="og:title"','property="og:description"','property="og:image"','name="twitter:card"'])
  assert.ok(html.includes(tag),'index.html has '+tag);
 const image=/property="og:image" content="https:\/\/[^/"]+(\/[^"]+)"/.exec(html)[1];
 const bytes=fs.readFileSync(path.join(G.PUB,image));
 assert.ok(bytes[0]===0xff&&bytes[1]===0xd8&&bytes.length<300*1024,'the share image is a JPEG under 300 KB');
 console.log('PASS the page has a description and a share image');
}

(async()=>{
 head();
 const browser=await PW.launch();
 try{
  for(const size of G.SIZES)await run(browser,size);
  await widths(browser);
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1);});
