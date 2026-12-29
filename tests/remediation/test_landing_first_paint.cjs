'use strict';
// Final QA 2026-12-08 (FM-5): on a slow phone the visitor's page drew the sign-in card
// (~2 s), then nothing for 4–5 s, then a loading card; the landing (the villa, what ACS
// does, «جرّب بدون حساب») came only with the 3D studio, 18–20 s in. Served like
// production (real CSP, every backend request aborted), with the studio's module entry
// held back DELAY_MS, as a slow link holds it:
//  - a first visit to «/» draws the landing before the studio exists, never the sign-in
//    card, and nothing blank between the first paint and the studio;
//  - its buttons work before the studio: «جرّب بدون حساب» closes it at once, the loading
//    card shows, and when the studio opens the description takes the focus;
//  - a returning visitor gets the loading card, never the sign-in card or a blank page,
//    and the landing is gone from the page once the studio opens;
//  - «?signin=1» still draws the sign-in card, with no landing in the page.
// The seconds on a throttled phone (CDP: CPU 4×, 1.6 Mbps, 150 ms RTT) are in the FM-5
// report; this test holds the order of what is drawn, not the seconds.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-landing-first-paint.test';
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(G.ROOT,'netlify.toml'),'utf8'))[1];
const MIME={'.jpg':'image/jpeg','.svg':'image/svg+xml','.png':'image/png','.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.webmanifest':'application/manifest+json'};
const PHONE={viewport:{width:393,height:852},isMobile:true,hasTouch:true};
const DELAY_MS=4000;

// What is on the screen, sampled in the page from the first paint on.
function sampler(){
  const log=[];
  const vis=el=>{if(!el)return false;const s=getComputedStyle(el);if(s.display==='none'||s.visibility==='hidden')return false;const r=el.getBoundingClientRect();return r.width>0&&r.height>0&&r.bottom>0&&r.top<innerHeight;};
  const sample=()=>{
    if(!performance.getEntriesByName('first-contentful-paint').length)return;
    const login=document.getElementById('login'),hero=document.getElementById('guestIntro'),card=document.getElementById('acsGuestFallback');
    const st={login:vis(login)&&!login.classList.contains('acs-hidden')&&vis(login.querySelector('.card')),
      landing:vis(hero)&&vis(hero.querySelector('#guestIntroTry')),loading:vis(card),studio:!!window.ACS?.guestWorkspaceReady};
    const key=JSON.stringify(st);if(log.at(-1)?.key!==key)log.push({key,at:Math.round(performance.now()),...st});
  };
  setInterval(sample,40);
  window.__seen=log;
}
async function open(browser,query,{returning=false}={}){
  const context=await browser.newContext(PHONE);
  if(returning)await context.addInitScript(()=>{try{if(!sessionStorage.getItem('t')){localStorage.setItem('acs_intro_seen_v3','1');localStorage.setItem('acs_guest_has_project_v2','1');sessionStorage.setItem('t','1');}}catch(e){}});
  await context.addInitScript(sampler);
  await context.route('**/*',async route=>{
    const url=new URL(route.request().url());
    if(url.origin!==ORIGIN||/^\/(?:v1|auth|rest|functions)(?:\/|$)/.test(url.pathname))return route.abort();
    const file=path.resolve(G.PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
    if(!file.startsWith(G.PUB+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    if(url.pathname==='/app/main.js')await new Promise(resolve=>setTimeout(resolve,DELAY_MS));
    return route.fulfill({status:200,headers:{'content-type':MIME[path.extname(file)]||'application/octet-stream','content-security-policy':CSP,'x-content-type-options':'nosniff'},body:fs.readFileSync(file)});
  });
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  page.goto(ORIGIN+'/'+query).catch(()=>{});
  return {context,page,errors};
}
const seen=page=>page.evaluate(()=>window.__seen.map(({key,...s})=>s));
const studioReady=page=>page.waitForFunction(()=>window.ACS?.guestWorkspaceReady&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:90000});

(async()=>{
  const browser=await PW.launch();
  try{
    // The welcome and legacy dialog handlers must work without
    // the 3D engine. Use the shipped markup with no external calls.
    {
      const read=file=>fs.readFileSync(path.join(G.ROOT,'public',file),'utf8');
      const page=await browser.newPage({viewport:{width:1280,height:800}});
      const errors=[];
      page.on('pageerror',error=>errors.push(error.message));
      await page.route('**/*',route=>route.abort());
      await page.setContent('<button id="opener">Open</button><style>#tracer,.ws-modal{display:none}.ws-modal.on{display:flex}</style>');
      await page.evaluate(({index})=>{
        const root=new DOMParser().parseFromString(index,'text/html');
        for(const id of ['guestIntro','tracer','wsModal'])document.body.append(root.getElementById(id));
        const el=id=>document.getElementById(id);
        el('trClose').onclick=()=>{el('tracer').style.display='none';};
        el('wsModalBody').innerHTML='<input hidden><input id="first"><input disabled>';
        el('wsModalActions').innerHTML='<button data-ws-action="commit" id="commit">Commit</button><button data-ws-action="cancel" id="cancel">Cancel</button>';
        el('cancel').onclick=()=>{el('wsModal').classList.remove('on');window.cancelled=true;};
        el('commit').onclick=()=>{window.committed=true;};
      },{index:read('index.html')});
      await page.addScriptTag({content:read('app/boot/a11y-baseline.js')});
      const focused=()=>page.evaluate(()=>document.activeElement.id);
      const key=async(k,id)=>{await page.keyboard.press(k);assert.equal(await focused(),id,k+' to '+id);};
      await page.focus('#guestIntroClose');
      await page.keyboard.press('Shift+Tab');
      assert.ok(await page.evaluate(()=>document.getElementById('guestIntro').contains(document.activeElement)));
      await key('Tab','guestIntroClose');
      for(const [id,first,last] of [['wsModal','first','cancel'],['tracer','trW','trClose']]){
        const sheet=page.locator('#'+id);
        assert.equal(await sheet.getAttribute('aria-hidden'),'true');
        await page.focus('#opener');
        await sheet.evaluate(el=>{if(el.id==='tracer')el.style.display='flex';else el.classList.add('on');});
        assert.equal(await sheet.getAttribute('aria-hidden'),null);
        assert.equal(await focused(),first);
        await key('Shift+Tab',last);await key('Tab',first);
        if(id==='wsModal'){
          await page.locator('#wsModalBody').evaluate(el=>el.replaceChildren());
          assert.equal(await focused(),'cancel','do not focus Commit on preview');
        }
        await key('Escape','opener');
        assert.equal(await sheet.getAttribute('aria-hidden'),'true');
      }
      assert.ok(await page.evaluate(()=>window.cancelled&&!window.committed));
      assert.deepEqual(errors,[]);
      await page.close();
      console.log('PASS desktop welcome, preview and tracer dialogs cycle Tab, escape safely and return focus');
    }
    // A first visit: the landing is the first thing drawn, and stays until the studio.
    {
      const {context,page,errors}=await open(browser,'');
      await page.locator('#guestIntro').waitFor({state:'visible'});
      assert.equal(await page.evaluate(()=>!!window.ACS?.guestWorkspaceReady),false,'the landing is drawn before the studio opens');
      assert.equal(await page.evaluate(()=>document.documentElement.classList.contains('acs-landing')&&document.documentElement.classList.contains('acs-guest-boot')),true);
      assert.equal(await page.locator('#guestIntroTitle').textContent(),'صِف مبناك بكلماتك، ونصمّمه لك');
      await page.waitForFunction(()=>{const i=document.querySelector('#guestIntro .guest-intro-picture img');return i.complete&&i.naturalWidth>0;});
      await studioReady(page);
      const log=await seen(page);
      assert.ok(log.length&&log[0].landing,'the first paint is the landing: '+JSON.stringify(log[0]));
      assert.ok(log.every(s=>!s.login),'the sign-in card is never drawn for a visitor: '+JSON.stringify(log.find(s=>s.login)));
      assert.ok(log.every(s=>s.landing||s.loading||s.studio),'nothing blank before the studio: '+JSON.stringify(log.find(s=>!(s.landing||s.loading||s.studio))));
      assert.ok(log.filter(s=>!s.studio).every(s=>s.landing),'the landing stays up until the studio takes it over');
      assert.equal(await page.locator('#guestIntro').isVisible(),true,'and after: the studio keeps the same card');
      assert.deepEqual(errors,[]);
      await context.close();
      console.log('PASS a first visit draws the landing first, never the sign-in card or a blank page');
    }
    // Its buttons work before the studio: «جرّب بدون حساب» now, the description when it opens.
    {
      const {context,page,errors}=await open(browser,'');
      await page.locator('#guestIntroTry').waitFor({state:'visible'});
      assert.equal(await page.evaluate(()=>!!window.ACS?.guestWorkspaceReady),false,'pressed before the studio opens');
      await page.locator('#guestIntroTry').tap();
      await page.locator('#guestIntro').waitFor({state:'detached'});
      assert.equal(await page.evaluate(()=>sessionStorage.getItem('acs_intro_left_v2')),'1','the landing is left for this visit');
      await studioReady(page);
      await page.waitForFunction(()=>document.activeElement?.id==='descText');
      const log=await seen(page);
      assert.ok(log.every(s=>!s.login)&&log.every(s=>s.landing||s.loading||s.studio),'no sign-in card and nothing blank after it closed: '+JSON.stringify(log));
      assert.deepEqual(errors,[]);
      await context.close();
      console.log('PASS «جرّب بدون حساب» works before the studio opens, and the description takes the focus when it does');
    }
    // A returning visitor: the loading card, then the studio; the landing is not in the page.
    {
      const {context,page,errors}=await open(browser,'',{returning:true});
      await page.locator('#acsGuestFallback').waitFor({state:'visible'});
      assert.equal(await page.evaluate(()=>!!window.ACS?.guestWorkspaceReady),false,'the loading card shows before the studio opens');
      await studioReady(page);
      const log=await seen(page);
      assert.ok(log.length&&log[0].loading&&!log[0].landing,'the first paint is the loading card: '+JSON.stringify(log[0]));
      assert.ok(log.every(s=>!s.login&&!s.landing)&&log.every(s=>s.loading||s.studio),'no sign-in card, no landing, nothing blank: '+JSON.stringify(log));
      assert.equal(await page.locator('#guestIntro').count(),0,'the landing is gone from the page');
      assert.deepEqual(errors,[]);
      await context.close();
      console.log('PASS a returning visitor sees the loading card, then the studio');
    }
    // Outside check 2026-12-29: «الرئيسية» on the site's other pages opened the studio for whoever had
    // closed the first page before. It opens the first page, also with a project saved on the device,
    // and once left again a reload returns to the project.
    for(const [from,name] of [['terms.html','الرئيسية'],['terms.html','العودة إلى الصفحة الرئيسية'],['privacy.html','الرئيسية'],
      ['privacy.html','العودة إلى الصفحة الرئيسية'],['install/index.html','الرئيسية'],['404.html','الصفحة الرئيسية']]){
      const {context,page,errors}=await open(browser,from,{returning:true});
      const link=page.locator('a').filter({hasText:new RegExp('^(← )?'+name+'$')});
      await page.waitForURL('**/'+from);await link.waitFor();
      await page.evaluate(()=>sessionStorage.setItem('acs_intro_left_v2','1'));
      await link.tap();await page.waitForURL(url=>url.pathname==='/',{waitUntil:'commit'});
      await page.locator('#guestIntro').waitFor({state:'visible'});
      await page.waitForFunction(()=>window.__seen.length);
      if(name!=='الرئيسية')await studioReady(page);
      assert.equal(await page.evaluate(()=>!!document.elementFromPoint(innerWidth/2,innerHeight/2).closest('#guestIntro')),true,from+': nothing lies over the first page');
      const log=await seen(page);
      assert.ok(log.length&&log.every(s=>s.landing&&!s.login),from+' «'+name+'»: the first page from the first paint on, no loading screen or sign-in card: '+JSON.stringify(log));
      if(from==='404.html'){
        await page.locator('#guestIntroClose').tap();
        await page.locator('#guestIntro').waitFor({state:'detached'});
        assert.equal(new URL(page.url()).search,'','the address of the first page goes with it');
        await page.reload();await studioReady(page);
        assert.equal(await page.locator('#guestIntro').count(),0,'a reload returns to the model, not to the first page');
      }
      assert.deepEqual(errors,[]);
      await context.close();
    }
    console.log('PASS «الرئيسية» on the terms, privacy, install and not-found pages always opens the first page');
    // «?signin=1»: the sign-in card, as before, with no landing in the page.
    {
      const {context,page}=await open(browser,'?signin=1');
      await page.locator('#login .card').waitFor({state:'visible'});
      assert.equal(await page.getByRole('main').count(),1);
      assert.equal(await page.getByRole('navigation',{name:'المساعدة وسياسات الموقع'}).count(),1);
      assert.ok(await page.evaluate(()=>{
        const valid=(id,value)=>{const n=document.getElementById(id);n.value=value;return n.validity.valid;};
        return valid('siteW','20.5') && valid('siteD','25.25') && !valid('nFloors','1.5') && valid('nFloors','2');
      }));
      assert.equal(await page.locator('#guestIntro').count(),0,'a customer\'s page drops the visitor\'s landing');
      // Standalone apps have no browser Back button. Contact must not open
      // another page or discard what the visitor typed in either mode.
      await page.locator('#login[data-auth-mode="signin"]').waitFor();
      await page.locator('#acsAuthEmailToggle').click();
      await page.fill('#lgEmail','visitor@example.test');
      for(const mode of ['signin','signup']){
        if(mode==='signup')await page.locator('#lgSignup').click();
        const url=page.url();
        await page.locator('#acsContactOpen').click();
        const help=page.getByRole('dialog',{name:'تواصل معنا'});
        await help.waitFor({state:'visible'});
        assert.equal(await page.evaluate(()=>document.activeElement.id),'acsContactBack');
        assert.equal(context.pages().length,1);
        if(mode==='signup')await page.keyboard.press('Escape');
        else await page.locator('#acsContactBack').tap();
        await help.waitFor({state:'hidden'});
        await page.waitForFunction(()=>document.activeElement?.id==='acsContactOpen');
        assert.equal(await page.locator('#lgEmail').inputValue(),'visitor@example.test');
        assert.equal(await page.locator('#login').getAttribute('data-auth-mode'),mode);
        assert.equal(page.url(),url);
      }
      assert.equal(await page.evaluate(()=>document.documentElement.classList.contains('acs-guest-boot')),false);
      await context.close();
      console.log('PASS ?signin=1 draws the sign-in card, with no landing');
    }
  }finally{await browser.close();}
  console.log('PASS test_landing_first_paint (393x852, studio entry held '+DELAY_MS+' ms)');
})().catch(error=>{console.error(error);process.exit(1);});
