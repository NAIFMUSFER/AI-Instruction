'use strict';
// The first page has a box to write in (owner, 2 January 2027): its heading says «صِف مبناك
// بكلماتك», and until then the words had to wait for another press. What is held here:
//  - the box's own example, written as it stands, is drawn: one press, «فهمنا: …», «ارسم»;
//  - a villa is not drawn on the device: the press ends at the free account's link, in sight
//    and with the focus, and the words go along;
//  - pressed before the studio opens, the words are drawn when it does;
//  - however the card closes, the words are in the description's box, and a project saved on
//    the device still comes back, its own description above them;
//  - «أنشئ حسابًا» takes them to the account's card, before the studio opens and after it, and
//    «الرئيسية» brings them back to the box; where the browser keeps nothing, he is told;
//  - on a slow link the waiting page's own ways on, and a reload, keep them (independent look, 2 January 2027);
//  - a reload of the first page, Back from its foot links and «الرئيسية» there keep the box as it was;
//  - words another page has used since are not added to his building when Back opens the page they left,
//    and the account's card still has them after Back and Forward (second look, the same day);
//  - a browser without 3D takes them to the simple studio, and a project saved on the device stays as it is;
//  - with nothing written, the press opens the description (test_guest_intro.cjs), and the box
//    and the buttons fit the screen at the usual sizes.
// Needs public/vendor (tools/netlify-build.sh). Served from the repository at the official
// address; no account, provider or cloud call leaves the machine.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const fs=require('node:fs'),path=require('node:path');
// The account's card keeps a visitor's words on the official address only: the local copy is served there.
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(G.PUB,'app','boot','api-base.js'),'utf8'))[1],PHONE=G.SIZES[0];
const FLATS='عمارة سكنية 20 × 25 م، ثلاثة أدوار، كل دور شقتين';
const VILLA='فيلا دورين على أرض 20 في 25 متر، 5 غرف نوم ومجلس';
// The phone's runs are served as the published host serves them: «/pricing», not «/pricing.html».
const PRICES=/\/pricing(?:\.html)?$/;
const served=async(browser,size)=>{const made=await G.guestContext(browser,size,ORIGIN);if(size===PHONE)await G.asPublished(made.context,ORIGIN);return made;};
const box=page=>page.locator('#guestIntroBrief');
const words=page=>page.evaluate(()=>document.getElementById('descText').value);
const ready=page=>page.waitForFunction(()=>window.ACS?.guestWorkspaceReady&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:90000});
const inSight=(page,selector)=>page.waitForFunction(s=>{
 const e=document.querySelector(s);if(!e?.getClientRects().length)return false;
 const r=e.getBoundingClientRect(),top=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
 return r.top>=0&&r.bottom<=innerHeight&&(top===e||e.contains(top));
},selector);

// The studio's own file waits until let() is called; what is pressed before it is pressed early.
async function held(browser,query=''){
 const {context,backend}=await served(browser,PHONE);
 let let_;const gate=new Promise(resolve=>{let_=resolve;});
 await context.route('**/app/main.js',async route=>{await gate;await route.fallback();});
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 page.goto(ORIGIN+'/'+query).catch(()=>{});
 await box(page).waitFor();
 assert.equal(await page.evaluate(()=>!!window.ACS?.guestWorkspaceReady),false,'the studio has not opened yet');
 return {context,page,errors,backend,open:let_};
}

async function draws(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 const example=(await box(page).getAttribute('placeholder')).replace(/^مثال: /,'').replace(/\u00a0/g,' ');
 assert.equal(example,FLATS,'the example is the one tried here');
 assert.equal(await page.getByLabel('اكتب وصف مبناك').getAttribute('id'),'guestIntroBrief','the box has its visible name');
 await box(page).fill(example);
 await G.press(page,size,'#guestIntroTry');
 await page.locator('#guestIntro').waitFor({state:'detached'});
 await page.locator('#guestConfirmDraw').waitFor();
 await inSight(page,'#guestConfirmDraw');
 assert.equal(await words(page),example);
 await G.press(page,size,'#guestConfirmDraw');
 await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.units_total===6);
 assert.deepEqual(errors,[]);assert.deepEqual(backend,[],'drawn on the device');
 await context.close();
 console.log('PASS '+size.name+': the box\'s example is drawn: «ارسم مسودتي», «فهمنا: …», «ارسم»');
}

async function villa(browser,size){
 const {context}=await G.guestContext(browser,size,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 await box(page).fill(VILLA);
 await G.press(page,size,'#guestIntroTry');
 const way='#guestClarifications a[href^="/?signin=1"]';
 await inSight(page,way);
 assert.match(await page.locator(way).innerText(),/سجّل مجانًا/);
 assert.equal(await page.evaluate(s=>document.activeElement===document.querySelector(s),way),true,'the way on has the focus');
 await page.waitForTimeout(400);   // the panel is drawn once more a moment after the words
 await inSight(page,way);
 assert.equal(await page.evaluate(s=>document.activeElement===document.querySelector(s),way),true,'and keeps it');
 await G.press(page,size,way);
 await page.locator('#acsAuthKept').filter({hasText:'وصفك محفوظ معك'}).waitFor();
 assert.deepEqual(errors,[]);
 await context.close();
 console.log('PASS '+size.name+': a villa ends at the free account, in sight, with his words');
}

async function early(browser){
 const {context,page,errors,backend,open}=await held(browser);
 await box(page).fill(FLATS);
 await page.locator('#guestIntroTry').tap();
 await page.locator('#guestIntro').waitFor({state:'detached'});
 open();
 await page.locator('#guestConfirmDraw').waitFor();
 assert.equal(await words(page),FLATS);
 assert.deepEqual(errors,[]);assert.deepEqual(backend,[]);
 await context.close();
 console.log('PASS written and pressed before the studio opens: drawn from when it does');
}

// The slow phone this page is drawn for: pressed, and the studio is still on its way when the waiting page comes.
async function waiting(browser){
 const arrive=async(text,press,after)=>{
  const {context,page,errors,backend,open}=await held(browser);
  await box(page).fill(text);
  await page.locator('#guestIntroTry').tap();
  await press(page);open();await after(page);
  assert.deepEqual(errors,[]);assert.deepEqual(backend,[]);
  await context.close();
 };
 const drawn=async page=>{await page.locator('#guestConfirmDraw').waitFor();assert.equal(await words(page),FLATS);};
 const tap=selector=>async page=>{await page.locator(selector).tap({timeout:30000});};
 await arrive(FLATS,async page=>{page.reload().catch(()=>{});await page.waitForLoadState('commit');await page.locator('#acsGuestFallback').waitFor();},drawn);
 await arrive(FLATS,tap('#guestFallbackReload'),drawn);
 await arrive(FLATS,tap('#guestFallbackLocal'),async page=>{
  await page.waitForURL('**/?guest=1&project=*');await ready(page);
  assert.equal(await words(page),FLATS);assert.equal(await page.locator('#descText').isVisible(),true,'in sight');
 });
 await arrive(VILLA,tap('#guestFallbackSignin'),async page=>{
  await page.locator('#acsAuthKept').filter({hasText:'وصفك محفوظ معك'}).waitFor();
  await page.goBack();await ready(page);
  await page.waitForFunction(text=>document.getElementById('descText').value===text,VILLA);
  assert.equal(await page.locator('#descText').isVisible(),true,'Back: in sight');
 });
 console.log('PASS on a slow link his words outlast the waiting page: tried again, simplified, the account and Back');
}

async function again(browser,size){
 const {context}=await served(browser,size);
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 const kept=async said=>{await box(page).waitFor();await page.waitForFunction(text=>document.getElementById('guestIntroBrief')?.value===text,VILLA,{timeout:5000}).catch(()=>{});
  assert.equal(await box(page).inputValue(),VILLA,size.name+': '+said);await ready(page);assert.equal(await box(page).inputValue(),VILLA,size.name+': '+said+', the studio open');};
 await box(page).fill(VILLA);
 await page.reload();await kept('a reload');
 await G.press(page,size,'#guestIntro a[href^="/pricing"]');await page.waitForURL(PRICES);
 await page.goBack();await kept('Back from the prices');
 await G.press(page,size,'#guestIntro a[href^="/pricing"]');await page.waitForURL(PRICES);
 await G.press(page,size,'.return-nav a[href="/?intro=1"]');await kept('«الرئيسية»');
 await box(page).fill('');await page.reload();await box(page).waitFor();await ready(page);
 assert.equal(await box(page).inputValue(),'','what he emptied stays empty');
 assert.deepEqual(errors,[]);
 await context.close();
 console.log('PASS '+size.name+': a reload, Back and «الرئيسية» leave the box as he wrote it');
}

// Back, later: the page his first words left is open again, and they have been used, or changed, since.
async function later(browser,size){
 const SECOND='عمارة سكنية 18 × 24 م، دورين، كل دور شقتين',THIRD='عمارة سكنية 16 × 20 م، دورين، كل دور شقة';
 const {context}=await served(browser,size);
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 const shut=()=>page.locator('#descText').isVisible().then(seen=>assert.equal(seen,false,size.name+': the panel stays closed'));
 await box(page).fill(FLATS);
 await G.press(page,size,'#guestIntro a[href^="/pricing"]');await page.waitForURL(PRICES);
 await G.press(page,size,'.return-nav a[href="/?intro=1"]');await ready(page);
 await box(page).fill(SECOND);await G.press(page,size,'#guestIntroTry');
 await G.press(page,size,'#guestConfirmDraw');
 await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.units_total===4);
 await page.evaluate(()=>window.ACS.persistence.save('T'));
 for(let i=0;i<8&&!PRICES.test(page.url());i++){await page.goBack();await page.waitForTimeout(300);}
 await page.goBack();await page.waitForURL(ORIGIN+'/');await ready(page);await page.waitForTimeout(600);
 assert.equal(await words(page),SECOND,size.name+': his building keeps its own description');
 assert.equal(await page.evaluate(()=>window.ACS.exportModel().meta.acs_apartment.units_total),4);await shut();
 // a copy left on a step of the page (ui/back-step.mjs) does not replace what he corrected after it
 await page.evaluate(([old,text])=>history.replaceState({...history.state,acsFirst:{text:old,action:'try',at:1},acsScope:window.ACS_AUTH.storageScope(),acsDescription:text},''),[SECOND,THIRD]);
 await page.reload();await ready(page);await page.waitForTimeout(600);
 assert.equal(await words(page),THIRD,size.name+': the corrected words stay');await shut();
 assert.deepEqual(errors,[]);await context.close();

 const next=await served(browser,size),tab=(await G.openGuest(next.context,ORIGIN,'',{landing:true})).page;
 const carried=()=>tab.evaluate(()=>sessionStorage.getItem('acs_carry_brief'));
 const card=async()=>{await tab.waitForURL(/[?&]signin=1/);await tab.locator('#acsAuthKept').filter({hasText:'وصفك محفوظ معك'}).waitFor();};
 await box(tab).fill(VILLA);await G.press(tab,size,'#guestIntroStart');await card();
 await tab.goBack();await ready(tab);await tab.waitForFunction(text=>document.getElementById('descText').value===text,VILLA);
 // On a phone the words come back in the open panel, which takes the step Forward would use (ui/back-step.mjs).
 if(size!==PHONE){await tab.goForward();await card();}
 assert.equal(await carried(),VILLA,size.name+': the words wait for the account after Back and Forward');
 // «الأسعار», Back, changed, then emptied: what the link took follows
 await tab.goto(ORIGIN+'/?intro=1');await ready(tab);await box(tab).fill(VILLA);
 await G.press(tab,size,'#guestIntro a[href^="/pricing"]');await tab.waitForURL(PRICES);
 await tab.goBack();await ready(tab);assert.equal(await box(tab).inputValue(),VILLA);
 await box(tab).fill(FLATS);assert.equal(await carried(),FLATS,size.name+': the copy follows what he changes');
 await box(tab).fill('');assert.equal(await carried(),null,size.name+': and goes when he empties the box');
 await next.context.close();
 console.log('PASS '+size.name+': words used since are not added to his building, and wait for the account after Back and Forward');
}

// A refusal leaves the keyboard on the button it answers, as a press in the studio does.
async function refused(browser){
 const size=G.SIZES[1],{context}=await G.guestContext(browser,size,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 await box(page).fill('عمارة سكنية');
 await page.locator('#guestIntroTry').focus();await page.keyboard.press('Enter');
 await page.locator('#guestIntro').waitFor({state:'detached'});
 await page.waitForFunction(()=>document.activeElement?.closest('#acsPanelMake'),null,{timeout:5000});
 assert.deepEqual(errors,[]);await context.close();
 console.log('PASS a computer\'s keyboard stays in the description after the press');
}

async function closed(browser,size){
 // His own project is on the device, with its description; he comes to the first page by «الرئيسية».
 const {context}=await G.guestContext(browser,size,ORIGIN);
 const first=await G.openGuest(context,ORIGIN,'?guest=1');
 await first.page.evaluate(()=>{window.ACS.setProjectPanelOpen(true);document.getElementById('acsTabMake').click();});
 await first.page.fill('#descText',FLATS);
 await first.page.locator('#genText').click();
 await first.page.locator('#guestConfirmDraw').click();
 await first.page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.units_total===6);
 assert.equal((await first.page.evaluate(()=>window.ACS.persistence.save('GUEST_TEST'))).ok,true);
 await first.page.close();
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 let let_;const gate=new Promise(resolve=>{let_=resolve;});
 await page.route('**/app/main.js',async route=>{await gate;await route.fallback();});
 page.goto(ORIGIN+'/?intro=1').catch(()=>{});
 await box(page).fill('أبغى ملحق فوق');
 await G.press(page,size,'#guestIntroClose');
 let_();await ready(page);
 await page.waitForFunction(()=>document.getElementById('descText').value.includes('ملحق'));
 assert.equal(await page.evaluate(()=>window.ACS.exportModel()?.meta?.acs_apartment?.units_total),6,size.name+': his saved project came back');
 assert.match(await page.locator('#acsGuestStatus').textContent(),/استُعيد/);
 assert.equal(await words(page),FLATS+'\nأبغى ملحق فوق',size.name+': its description, and under it what he wrote now');
 assert.equal(await page.locator('#descText').isVisible(),true,'in sight');
 assert.equal(await page.locator('#guestConfirm').isVisible(),false,'nothing is drawn that he did not ask for');
 assert.deepEqual(errors,[]);
 await page.close();await context.close();
 console.log('PASS '+size.name+': closed with words in the box, they are in the description, and the saved project comes back');
}

async function account(browser){
 // before the studio opens, by «أنشئ حسابًا», and back
 const a=await held(browser);
 await box(a.page).fill(VILLA);
 await a.page.locator('#guestIntroStart').tap();
 a.open();
 await a.page.locator('#acsAuthKept').filter({hasText:'وصفك محفوظ معك'}).waitFor();
 await a.page.waitForFunction(()=>document.getElementById('acsAuthTitle').textContent==='حساب جديد');   // the card takes its form once the sign-in code runs
 await a.page.locator('#login .auth-privacy a[href^="/pricing"]').tap();await a.page.waitForURL(PRICES);
 await a.page.locator('.return-nav a',{hasText:'الرئيسية'}).tap();
 await ready(a.page);
 assert.equal(await box(a.page).inputValue(),VILLA,'«الرئيسية»: his words are in the first page\'s box');
 // after it, by «تسجيل الدخول»
 await a.page.locator('#guestIntroSignin').tap();
 await a.page.locator('#acsAuthKept').filter({hasText:'وصفك محفوظ معك'}).waitFor();
 assert.deepEqual(a.errors,[]);
 await a.context.close();
 // A browser that keeps nothing: he stays, his words stay, and he is told.
 for(const when of ['before','after']){
  const b=await held(browser);
  if(when==='after'){b.open();await ready(b.page);}
  await b.page.evaluate(()=>{const set=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(this===sessionStorage)throw new Error('full');return set.call(this,k,v);};});
  await box(b.page).fill(VILLA);
  await b.page.locator('#guestIntroStart').tap();
  await b.page.locator('#guestIntroSaid').filter({hasText:'تعذّر نقل وصفك'}).waitFor();
  assert.equal(await box(b.page).inputValue(),VILLA);
  assert.equal(new URL(b.page.url()).search,'');
  b.open();await b.context.close();
 }
 console.log('PASS the account\'s card keeps his words, from before the studio and after it, and «الرئيسية» brings them back; what cannot be kept is said');
}

async function without3d(browser){
 const {context}=await G.guestContext(browser,PHONE,ORIGIN);
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(ORIGIN+'/');
 await box(page).fill(FLATS);
 await page.locator('#guestIntroTry').tap();
 await page.locator('#guestSoftwareStudio[data-recovery=complete]').waitFor();
 assert.equal(await words(page),FLATS,'the simple studio opens with what he wrote');
 await page.locator('#guestSoftwareSubmit').tap();
 await page.locator('#guestConfirmDraw').waitFor();
 assert.deepEqual(errors,[]);
 await context.close();
 console.log('PASS without 3D the simple studio opens with his words');
}

// A building saved on the device, and a browser that cannot run the 3D: his new words are not hidden under it.
async function savedWithout3d(browser){
 const {context}=await G.guestContext(browser,PHONE,ORIGIN);
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(ORIGIN+'/?guest=1&new=1');
 await page.locator('#guestSoftwareStudio[data-recovery=complete]').waitFor();
 const home=page.url();
 await page.fill('#descText',FLATS);await page.locator('#guestSoftwareSubmit').tap();await page.locator('#guestConfirmDraw').tap();
 await page.locator('#guestSaveStatus').filter({hasText:'محفوظ على هذا الجهاز'}).waitFor();
 const STORE='مستودع 30 × 40 م';
 await page.goto(home+'&intro=1',{waitUntil:'commit'});
 await box(page).focus();
 await page.keyboard.type(STORE,{delay:250});await page.waitForTimeout(3000);   // the 3D fails while he writes: his saved building waits
 assert.equal(await box(page).inputValue(),STORE,'the page does not change under his hands');
 await page.locator('#guestIntroTry').tap();
 const id=new URL(home).searchParams.get('project');
 await page.waitForURL(url=>url.searchParams.has('project')&&url.searchParams.get('project')!==id);   // a project of their own
 await page.locator('#guestSoftwareStudio[data-recovery=complete]').waitFor();
 assert.equal(await words(page),STORE);
 assert.equal(await page.locator('#descText').isVisible(),true,'his new words are in sight');
 await page.goto(home);
 await page.locator('#guestSoftwareResult').waitFor();
 assert.match(await page.locator('#guestSoftwareFacts').innerText(),/20 × 25/,'the saved building is as it was');
 assert.deepEqual(errors,[]);await context.close();
 console.log('PASS without 3D and with a building saved: his new words open a project of their own');
}

async function fits(browser){
 for(const [width,height] of [[360,640],[360,740],[375,667],[393,852],[430,932],[768,1024],[820,1180],[834,1112],[1024,768],[1280,720],[1440,900]]){
  const {context}=await G.guestContext(browser,{name:'x',viewport:{width,height}},ORIGIN);
  await context.route('**/app/main.js',route=>route.abort());
  const page=await context.newPage();await page.goto(ORIGIN+'/');await box(page).waitFor();
  const seen=await page.evaluate(()=>{const c=document.getElementById('guestIntro'),b=document.getElementById('guestIntroBrief');
   return {over:c.scrollHeight-c.clientHeight,cut:b.scrollHeight-b.clientHeight,side:document.documentElement.scrollWidth-innerWidth,
    font:parseFloat(getComputedStyle(b).fontSize),picture:document.querySelector('.guest-intro-gallery').clientHeight,
    low:Math.max(...['guestIntroBrief','guestIntroTry','guestIntroStart','guestIntroSample'].map(id=>document.getElementById(id).getBoundingClientRect().bottom))-innerHeight};});
  // other machines' letters may be a little taller: what must be in sight is the box and the buttons
  assert.ok(seen.low<=0&&seen.side<=0&&seen.cut<=2&&seen.font>=16&&seen.picture>=120,width+'x'+height+' '+JSON.stringify(seen));
  await context.close();
 }
 console.log('PASS the box, its buttons and the picture fit at eleven sizes');
}

(async()=>{
 const only=(process.env.ACS_BOX_CASES||'').split(',').filter(Boolean),want=name=>!only.length||only.includes(name);
 const browser=await PW.launch();
 try{
  if(want('fits'))await fits(browser);
  for(const size of G.SIZES){
   if(want('draws'))await draws(browser,size);
   if(want('villa'))await villa(browser,size);
   if(want('closed'))await closed(browser,size);
   if(want('again'))await again(browser,size);
   if(want('later'))await later(browser,size);
  }
  if(want('waiting'))await waiting(browser);
  if(want('refused'))await refused(browser);
  if(want('early'))await early(browser);
  if(want('account'))await account(browser);
 }finally{await browser.close();}
 if(want('simple')){
  const flat=await PW.launch({args:['--disable-webgl']});
  try{await without3d(flat);await savedWithout3d(flat);}finally{await flat.close();}
 }
 console.log('PASS test_first_page_box');
})().catch(error=>{console.error(error);process.exit(1);});
