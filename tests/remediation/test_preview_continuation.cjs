'use strict';
// Exercise the branch-only post-build transform on a disposable copy. The
// production link is inspected but never followed. All pages and assets are local.
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const {ROOT,PUB,SIZES,guestContext,press}=require('./lib_guest_browser.cjs');

const ORIGIN='https://acs-branch-preview.test';
const SIGNIN='https://acscube.com/?signin=1';
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
const retreat='استراحة عائلية على أرض ٣٦ × ٤٤ م، مبنيان منفصلان وحديقة ومجلس مستقل.';
const offices='أحتاج مبنى مكاتب على أرض ٢٤×٣٨ متر.\nطابقان وصالة اجتماعات.';
const shop='صالون حلاقة 6 × 10';
const standard='عمارة سكنية بعرض 20 م وعمق 25 م، أرضي وأول. شقتان في كل دور، وفي كل شقة ثلاث غرف نوم وصالة ومطبخ';
const partial=standard+'؛ غرفة تأمّل معزولة بجوار المكتبة.';
const closed='عيادة أسنان من دورين على أرض 20 × 30 م';

function buildPreview(tmp){
 const pub=path.join(tmp,'public');
 fs.cpSync(PUB,pub,{recursive:true,filter:src=>src!==path.join(PUB,'vendor')});
 execFileSync(process.env.PYTHON||'python3',[path.join(ROOT,'tools/isolate-preview.py')],{
  cwd:tmp,env:{...process.env,BRANCH:'acs-staging-20261228',CONTEXT:'branch-deploy'}
 });
 assert.match(fs.readFileSync(path.join(pub,'index.html'),'utf8'),/noindex,nofollow,noarchive/);
 return pub;
}

async function run(browser,software,size,pub){
 const {context,backend}=await guestContext(browser,size,ORIGIN,{serviceWorkers:'block'});
 const errors=[],label=(software?'software':'webgl')+' '+size.viewport.width+'px';
 try{
  // The harness serves untouched assets (including vendor) and rejects every
  // non-local request. Serve the transformed pages, scripts and CSS ahead of it.
  await context.route('**/*',async route=>{
   const url=new URL(route.request().url());
   if(url.origin!==ORIGIN||route.request().method()!=='GET')return route.fallback();
   const file=path.resolve(pub,'.'+(url.pathname==='/'?'/index.html':url.pathname));
   const type=MIME[path.extname(file)];
   if(!file.startsWith(pub+path.sep)||!type||!fs.existsSync(file))return route.fallback();
   return route.fulfill({status:200,body:fs.readFileSync(file),headers:{
    'content-type':type,'content-security-policy':CSP,'x-content-type-options':'nosniff'
   }});
  });
  const page=await context.newPage(),field=page.locator('#descText');
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   // A local observer only. Never access the workstation's real clipboard.
   window.previewWrites=[];
   const clipboard={writeText:async text=>{
    if(window.previewClipboard==='deny')throw new DOMException('Permission denied','NotAllowedError');
    if(window.previewClipboard==='pending')return new Promise((resolve,reject)=>{window.rejectCopy=reject;});
    window.previewWrites.push(text);
   }};
   Object.defineProperty(navigator,'clipboard',{get:()=>window.previewClipboard==='missing'?undefined:clipboard});
  });
  await page.goto(ORIGIN+'/?guest=1&new=1');
  await page.locator((software?'#guestSoftwareStudio':'#acsGuestBanner')+'[data-recovery=complete]').waitFor();
  assert.equal(await page.evaluate(()=>window.ACS_API.source()),'preview');
  const at=page.url(),submit=software?'#guestSoftwareSubmit':'#genText';
  page.setDefaultTimeout(20000);
  const block=page.locator('.guest-preview-route:visible');
  const writes=()=>page.evaluate(()=>window.previewWrites);
  const storage=()=>page.evaluate(()=>[JSON.stringify(localStorage),JSON.stringify(sessionStorage)]);
  const unchanged=async expected=>{
   assert.equal(page.url(),at,'no navigation');
   assert.equal(context.pages().length,1,'no new tab opens by itself');
   assert.deepEqual(await writes(),expected,'clipboard changes only on explicit copy');
   assert.ok(await page.evaluate(()=>[localStorage,sessionStorage].every(store=>
    !store.getItem('acs_carry_brief')&&!store.getItem('acs_carry_origin'))),'no account handoff in preview');
   assert.equal(await page.evaluate(()=>window.ACS.exportModel()),null,'nothing was drawn or substituted');
   assert.deepEqual(backend,[],'no account or external request');
  };
  const route=async()=>{
   await block.first().waitFor({timeout:12000});
   assert.equal(await block.count(),1,label+' offers a single continuation');
   const link=block.locator('a.guest-open-designer');
   assert.match(await block.innerText(),/التكلفة/,'cost is reviewed separately on the main site');
   assert.match(await block.innerText(),/لا ينتقل وصفك تلقائيًا/,'copy and paste are explicit');
   assert.ok(await link.isVisible());assert.ok(await block.locator('button.guest-copy-brief').isVisible());
   assert.equal(await link.getAttribute('href'),SIGNIN,'no brief in the URL');
   assert.equal(await link.getAttribute('target'),'_blank');
   const rel=(await link.getAttribute('rel')||'').split(/\s+/);
   assert.ok(rel.includes('noopener')&&rel.includes('noreferrer'));
   assert.equal(await link.getAttribute('referrerpolicy'),'no-referrer');
   assert.equal(await page.locator('a[href^="/?signin=1"]:visible').count(),0,'no dead preview login');
   assert.ok(await block.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'the actions fit the panel');
  };
  const copyButton='.guest-preview-route:visible button.guest-copy-brief';
  const copy=async(text,before,failure=null)=>{
   await unchanged(before);
   const stored=await storage();
   await page.evaluate(value=>{window.previewClipboard=value;},failure);
   await press(page,size,copyButton);
   if(failure){
    await page.waitForFunction(()=>{const f=document.getElementById('descText');
     return document.activeElement===f&&f.selectionStart===0&&f.selectionEnd===f.value.length;
    },null,{timeout:5000});
    assert.match(await block.locator('[role="status"]').innerText(),/تعذّر النسخ التلقائي.*حدّدنا وصفك.*نسخ/,'manual copy is explained');
   }else{
    await page.waitForFunction(n=>window.previewWrites.length===n,before.length+1,{timeout:5000});
    assert.match(await block.locator('[role="status"]').innerText(),/تم نسخ الوصف/);
   }
   assert.equal(await field.inputValue(),text);
   assert.deepEqual(await storage(),stored,'copy does not persist a handoff');
   await unchanged(failure?before:[...before,text]);
  };

  await field.fill(retreat);
  await page.locator('#guestClarifications[data-account]').waitFor();
  await route();await copy(retreat,[]);
  assert.ok(await page.locator(submit).isHidden(),'no local alternative for this programme');
  // A second submit through the underlying control cannot add a duplicate offer.
  await page.locator(submit).evaluate(b=>b.click());
  await route();await unchanged([retreat]);

  // A browser permission prompt can finish after an edit. Its rejection may
  // neither select the new request nor display an obsolete status.
  await page.evaluate(()=>{window.previewClipboard='pending';});
  await press(page,size,copyButton);
  await page.waitForFunction(()=>typeof window.rejectCopy==='function');
  await field.fill('');await block.waitFor({state:'hidden',timeout:5000});
  await field.fill(offices);
  await page.locator('#guestClarifications[data-account]').waitFor();
  await route();
  await page.evaluate(()=>window.rejectCopy(new DOMException('Denied','NotAllowedError')));
  assert.ok(await field.evaluate(el=>el.selectionStart===el.selectionEnd),'no obsolete selection');
  assert.equal(await block.locator('[role="status"]').textContent(),'','the previous copy confirmation has gone');
  await copy(offices,[retreat],'missing');
  await copy(offices,[retreat],'deny');
  await copy(offices,[retreat]);

  // A type absent from the up-front review is only refused on local submit.
  await field.fill('');
  await field.fill(shop);
  await page.locator('#guestClarifications[data-review]:not([data-account])').waitFor();
  assert.equal(await block.count(),0);
  await press(page,size,submit);
  await route();await copy(shop,[retreat,offices]);

  await field.fill('');
  await field.fill(standard);
  await page.locator('#guestClarifications:not([data-account])').waitFor();
  assert.equal(await block.count(),0);
  await field.fill(partial);await press(page,size,submit);
  await page.locator('#guestConfirm[data-mode="confirm"]').waitFor();
  assert.match(await page.locator('#guestConfirmRequirements').innerText(),/غرفة تأمّل/);
  assert.equal(await page.locator('#guestConfirmDraw').textContent(),'ارسم المسودة الجزئية');
  await route();await copy(partial,[retreat,offices,shop]);
  await field.fill(closed);
  await page.locator('#guestConfirm').waitFor({state:'hidden'});
  await block.waitFor({state:'hidden',timeout:5000});
  await press(page,size,submit);
  assert.equal(await block.count(),0,'a closed type gets no designer invitation');
  assert.equal(await page.locator('a.guest-open-designer:visible').count(),0);
  await unchanged([retreat,offices,shop,partial]);
  assert.deepEqual(errors,[]);
  console.log('PASS',label,'preview continuation, clipboard fallback, partial drawing and closed type');
 }finally{await context.close();}
}

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-branch-guest-'));
 try{
  const pub=buildPreview(tmp);
  for(const software of [true,false]){
   const browser=await PW.launch({args:software?['--disable-webgl']:['--enable-unsafe-swiftshader']});
   try{for(const size of SIZES)await run(browser,software,size,pub);}
   finally{await browser.close();}
  }
 }finally{fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
