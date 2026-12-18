'use strict';
// A synthetic local-only project. Exercise real transactions, forcing only one failed write.
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto');
const PW=require('../../tools/pw_chromium.js');
const pub=path.resolve(__dirname,'../../public'),origin='https://guest.test';
const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
const out=process.env.ACS_PRODUCT_EVIDENCE;
const report={checks:[],denied:[],errors:[],hashes:{}};
const check=(id,ok)=>{assert.ok(ok,id);report.checks.push(id);console.log('PASS',id);};
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');
async function run(){
  const browser=await PW.launch({args:['--disable-webgl']});
  report.version=browser.version();
  if(out)fs.mkdirSync(out,{recursive:true});
  const c=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,locale:'ar-SA',serviceWorkers:'block'});
  await c.route('**/*',route=>{
    const req=route.request(),url=new URL(req.url());
    const file=path.resolve(pub,'.'+(url.pathname==='/'?'/index.html':url.pathname));
    if(req.method()!=='GET'||url.origin!==origin||!file.startsWith(pub+path.sep)){
      report.denied.push(req.method()+' '+url.pathname);return route.abort();
    }
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    const body=fs.readFileSync(file);
    if(/guest-software-studio|brief-decisions|guest-floor-plan/.test(file))report.hashes[url.pathname]=hash(body);
    return route.fulfill({body,contentType:mime[path.extname(file)]||'application/octet-stream'});
  });
  const p=await c.newPage();c.setDefaultTimeout(45000);
  c.on('page',page=>page.on('pageerror',e=>report.errors.push(e.message)));
  p.on('pageerror',e=>report.errors.push(e.message));
  const shot=async(name,page=p)=>{if(out)await page.screenshot({path:path.join(out,name+'.png')});};
  const loaded='#guestSoftwareStudio[data-recovery=complete]';
  const saved=page=>page.waitForFunction(()=>document.getElementById('guestSaveStatus')?.textContent==='محفوظ على هذا الجهاز');
  const model=page=>page.evaluate(()=>window.ACS.exportModel());
  const download=async(page,selector,file)=>{
    const [d]=await Promise.all([page.waitForEvent('download'),page.locator(selector).tap()]);
    if(out)await d.saveAs(path.join(out,file));
    const body=fs.readFileSync(await d.path());
    report.hashes[file]=hash(body);
    return body.toString();
  };
  const brief='عمارة سكنية ٢٤×٢٨ م، ٣ أدوار، شقتين في كل دور';
  try{
    await p.goto(origin+'/?guest=1&new=1',{waitUntil:'commit'});await p.locator(loaded).waitFor();
    await p.locator('#guestSoftwareSubmit').tap();
    check('guestSoftwareSubmit.empty',await p.locator('#descText').getAttribute('aria-invalid')==='true');
    await p.locator('#descText').fill(brief);await p.locator('#guestSoftwareSubmit').tap();
    await p.locator('#guestConfirmEdit').tap();
    check('guestConfirmEdit.focus',await p.evaluate(()=>document.activeElement.id==='descText'&&!window.ACS.exportModel()));
    await p.locator('#guestSoftwareSubmit').tap();
    await c.setOffline(true);
    await p.evaluate(()=>{
      const add=IDBObjectStore.prototype.add;
      IDBObjectStore.prototype.add=function(...args){
        if(this.name==='records'){
          IDBObjectStore.prototype.add=add;
          throw new DOMException('Controlled write failure','QuotaExceededError');
        }
        return add.apply(this,args);
      };
    });
    const start=Date.now();
    await p.locator('#guestConfirmDraw').tap();await p.locator('#guestSoftwareResult').waitFor();
    report.drawMs=Date.now()-start;
    const original=await model(p);
    check('guestConfirmDraw.offline',original.meta.acs_apartment.units_total===6&&!await p.evaluate(()=>navigator.onLine));
    await p.locator('#guestRetrySave').waitFor();
    await shot('01-retry');
    check('guestSaveStatus.no-false-success',(await p.locator('#guestSaveStatus').innerText()).includes('تعذّر'));
    const backup=JSON.parse(await download(p,'#guestExport','backup.json'));
    assert.deepEqual(backup,original);check('guestExport.offline',true);
    await p.locator('#guestRetrySave').tap();await saved(p);
    check('guestRetrySave.real-transaction',!await p.locator('#guestRetrySave').isVisible());
    const views=new Set();
    for(const view of ['exterior','cutaway','detail','interior','top']){
      await p.locator('#guestSoftwareView').selectOption(view);
      views.add(hash(await p.locator('#guestSoftwareCanvas').evaluate(e=>e.toDataURL())));
      assert.equal(await p.locator('#guestSoftwareViewError').isVisible(),false);
    }
    check('guestSoftwareView.distinct',views.size===5);
    await p.locator('#guestSoftwareLevel').selectOption('1');
    check('guestSoftwareLevel.cutaway',await p.locator('#guestSoftwareView').inputValue()==='cutaway');
    const plan=Date.now();await p.locator('#guestPlan').tap();
    const svg=p.locator('#guestPlanViewport svg');await svg.waitFor();
    report.planMs=Date.now()-plan;
    check('guestPlan.open-selected',await svg.getAttribute('data-level-index')==='1');
    await p.locator('#guestPlanFloor').selectOption('0');
    check('guestPlanFloor.change',await svg.getAttribute('data-level-index')==='0');
    const room=p.locator('#guestPlanRoom');await room.selectOption({index:1});
    check('guestPlanRoom.dimensions',(await p.locator('#guestPlanDetails').innerText()).includes('م²'));
    const key=p.locator('#guestPlanKey');
    if(await key.isVisible()){
      await key.locator('summary').tap();check('guestPlanKey.names',await key.locator('p').isVisible());
      await key.locator('summary').tap();
    }
    await p.locator('#guestPlanZoom').tap();
    check('guestPlanZoom.zoom',await p.locator('#guestPlanZoom').getAttribute('aria-pressed')==='true');
    await p.locator('#guestPlanZoom').tap();await shot('02-plan');
    check('guestPlanDownload.svg',(await download(p,'#guestPlanDownload','ground.svg')).includes('data-level-index="0"'));
    await p.locator('#guestPlanClose').tap();
    await p.waitForFunction(()=>document.activeElement.id==='guestPlan');
    check('guestPlanClose.focus',true);
    await c.setOffline(false);await p.reload({waitUntil:'commit'});await p.locator(loaded).waitFor();
    assert.deepEqual(await model(p),backup);check('guestExport.recovered-after-reload',true);
    await shot('03-restored');
    const sibling=await c.newPage();
    await sibling.goto(p.url(),{waitUntil:'commit'});await sibling.locator(loaded).waitFor();
    assert.deepEqual(await model(sibling),backup);
    await p.locator('#guestRevise').tap();await p.locator('#guestApplyRevision').tap();
    check('guestRevise.empty',await p.locator('#guestRevisionText').getAttribute('aria-invalid')==='true');
    await p.locator('#guestRevisionText').fill('خل في كل دور ثلاث شقق');await p.locator('#guestApplyRevision').tap();
    await p.locator('#guestRevisionError').waitFor();await p.locator('#guestCancelRevision').tap();
    assert.deepEqual(await model(p),backup);check('guestCancelRevision.unchanged',true);
    const revise=async(page,change)=>{
      await page.locator('#guestRevise').tap();await page.locator('#guestRevisionText').fill(change);
      await page.locator('#guestApplyRevision').tap();await page.locator('#guestRevisionDialog').waitFor({state:'hidden'});
    };
    await revise(p,'خلّ وسط العمارة فناء مفتوح للسماء وحافظ على عدد الشقق');await saved(p);
    const latest=await model(p);
    check('guestApplyRevision.courtyard',latest.levels.filter(l=>l.kind!=='roof').every(l=>latest.floors[l.template].courtyards.length===1));
    await revise(sibling,'خلّ المدخل من الجنوب');await sibling.locator('#guestOpenSaved').waitFor();
    check('guestSaveStatus.conflict',!await sibling.locator('#guestRetrySave').isVisible());
    report.layout=[];
    for(const [w,h] of [[320,568],[360,800],[393,852],[430,932],[768,1024],[1440,900]]){
      for(const [width,height] of [[w,h],[h,w]]){
        await sibling.setViewportSize({width,height});
        const bounds=await sibling.evaluate(()=>{
          const box=document.getElementById('guestSoftwareStudio'),status=document.getElementById('guestSaveStatus');
          const controls=[...document.querySelectorAll('#guestSoftwareResult :is(a,button,select)')].filter(e=>e.checkVisibility());
          const size=document.querySelector('#guestSoftwareFacts bdi');
          return {width:innerWidth,height:innerHeight,overflow:box.scrollWidth-box.clientWidth,
            clipped:status.scrollWidth>status.clientWidth+1||status.scrollHeight>status.clientHeight+1,
            minHeight:Math.min(...controls.map(e=>e.getBoundingClientRect().height)),
            dimensions:size?.textContent==='24 × 28'&&getComputedStyle(size).direction==='ltr'};
        });
        report.layout.push(bounds);
        assert.ok(bounds.overflow<=1&&!bounds.clipped&&bounds.minHeight>=43&&bounds.dimensions,JSON.stringify(bounds));
        if(width===320||width===1440)await shot('04-conflict-'+width,sibling);
      }
    }
    await sibling.setViewportSize({width:393,height:852});
    await shot('04-conflict',sibling);
    const unsaved=JSON.parse(await download(sibling,'#guestExport','other-tab.json'));
    assert.deepEqual(unsaved,await model(sibling));
    assert.notDeepEqual(unsaved,latest);
    const [verified]=await Promise.all([c.waitForEvent('page'),sibling.locator('#guestOpenSaved').tap()]);
    await verified.locator(loaded).waitFor();
    assert.deepEqual(await model(verified),latest);assert.deepEqual(await model(sibling),unsaved);
    check('guestOpenSaved.preserve-both',true);await shot('05-confirmed',verified);
    assert.deepEqual(report.errors,[]);assert.deepEqual(report.denied,[]);
  }catch(e){await shot('error').catch(()=>{});throw e;}
  finally{
    if(out)fs.writeFileSync(path.join(out,'report.json'),JSON.stringify(report,null,2));
    await browser.close();
  }
}
run().catch(e=>{console.error(e);process.exitCode=1;});
