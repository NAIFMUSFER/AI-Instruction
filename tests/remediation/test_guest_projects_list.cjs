'use strict';
// «مشاريعي على هذا الجهاز»: a draft started from «ابدأ تصميم مبناك» (its own
// URL) must stay findable from the main link, and the page must say how to move
// a project to another device (download the JSON, import it there).
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const L=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-projects.test';
async function renderedSize(page, list) {
 const size=page.locator(list+' bdi').filter({hasText:'24 × 25'});
 assert.equal(await size.count(),1);
 const order=await size.evaluate(el=>{
  const range=document.createRange();
  const x=i=>{range.setStart(el.firstChild,i);range.setEnd(el.firstChild,i+1);return range.getBoundingClientRect().left;};
  return getComputedStyle(el).direction==='ltr'&&x(0)<x(3)&&x(3)<x(5);
 });
 assert.equal(order,true,list+': the width appears to the left of the depth');
}
async function run(){
 const browser=await PW.launch();let passed=0;
 try{
  for(const size of L.SIZES){
   const {context,backend}=await L.guestContext(browser,size,ORIGIN);
   // 1. The main link: the sample project (the villa on its plot), saved on this device.
   const root=await L.openGuest(context,ORIGIN,'?guest=1');
   assert.equal((await root.page.evaluate(()=>window.ACS.persistence.save('PROJECTS_ROOT'))).ok,true);
   // 2. A separate draft with its own URL, holding a 24 m apartment building made from the residential sample.
   const draft=await L.openGuest(context,ORIGIN,'?guest=1&new=1');
   const draftUrl=draft.page.url();assert.match(draftUrl,/project=[0-9a-f-]{36}/);
   await L.showResidential(draft.page);
   const sample=await draft.page.evaluate(()=>window.ACS.exportModel());
   const model=JSON.parse(JSON.stringify(sample));model.meta.name='عمارة أبو فهد';model.meta.acs_apartment.source='local_brief';model.meta.acs_apartment.width_m=24;model.site.w=24;
   await draft.page.locator('#impFile').setInputFiles({name:'draft.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(model))});
   await draft.page.waitForFunction(()=>window.ACS.exportModel()?.meta?.name==='عمارة أبو فهد');
   assert.equal((await draft.page.evaluate(()=>window.ACS.persistence.save('PROJECTS_DRAFT'))).ok,true);
   await draft.page.close();

   // 3. Back on the main link, the list shows both and links to the draft.
   const page=root.page;await page.reload();
   await page.waitForFunction(()=>window.ACS?.guestWorkspace&&document.getElementById('acsGuestBanner').dataset.recovery==='complete');
   // «مشروع جديد» lists the visitor's own projects under the ways to begin; the sample is not theirs.
   await L.press(page,size,'#guestStart');
   await page.locator('#guestRecent').waitFor({state:'visible'});
   const recent=await page.locator('#guestRecentList > li').evaluateAll(items=>items.map(li=>({text:li.innerText,href:li.querySelector('a')?.getAttribute('href')||null})));
   assert.equal(recent.length,1,size.name+': only the visitor\'s own project is listed '+JSON.stringify(recent));
   await renderedSize(page,'#guestRecentList');
   assert.match(recent[0].text,/عمارة أبو فهد/);assert.match(recent[0].text,/24 × 25 م/);
   assert.equal(recent[0].href,new URL(draftUrl).pathname+new URL(draftUrl).search,size.name+': the recent row opens the draft');
   assert.ok((await page.locator('#guestRecentList a').boundingBox()).height>=44,'44px recent project row');
   await page.keyboard.press('Escape');await page.locator('#guestStartDialog').waitFor({state:'hidden'});
   await L.press(page,size,'#guestTools');
   const entry=page.locator('#guestProjects');
   assert.equal((await entry.textContent()).trim(),'مشاريعي على هذا الجهاز');
   const box=await entry.boundingBox();assert.ok(box.height>=44,'44px menu entry');
   await L.press(page,size,'#guestProjects');
   const dialog=page.locator('#guestProjectsDialog');await dialog.waitFor({state:'visible'});
   await page.waitForFunction(()=>document.getElementById('guestProjectsList').getAttribute('aria-busy')==='false');
   await page.keyboard.press('Escape');
   await dialog.waitFor({state:'detached'});
   assert.equal(await page.evaluate(()=>document.activeElement.id),'guestTools','return to the visible menu trigger');
   await L.press(page,size,'#guestTools');await L.press(page,size,'#guestProjects');
   await page.waitForFunction(()=>document.getElementById('guestProjectsList')?.getAttribute('aria-busy')==='false');
   const rows=await page.locator('#guestProjectsList > li').evaluateAll(items=>items.map(li=>({text:li.innerText,current:li.getAttribute('aria-current'),href:li.querySelector('a')?.getAttribute('href')||null})));
   assert.equal(rows.length,2,size.name+': both local projects are listed '+JSON.stringify(rows));
   assert.equal(rows[0].current,'true');assert.match(rows[0].text,/المشروع المفتوح الآن/);assert.match(rows[0].text,/الفيلا التجريبية/);
   const other=rows[1];
   await renderedSize(page,'#guestProjectsList');
   assert.match(other.text,/عمارة أبو فهد/);assert.match(other.text,/24 × 25 م/);assert.match(other.text,/آخر حفظ/);
   assert.equal(other.href,new URL(draftUrl).pathname+new URL(draftUrl).search,size.name+': the row links to the draft');
   // How to move a project to another device, with both actions in place.
   const help=await dialog.innerText();
   assert.match(help,/على هذا الجهاز فقط/);assert.match(help,/نقل مشروع إلى جهاز آخر/);assert.match(help,/JSON/);
   const [download]=await Promise.all([page.waitForEvent('download'),L.press(page,size,'#guestProjectsDownload')]);
   assert.match(download.suggestedFilename(),/\.json$/,'download names a JSON file');
   const [chooser]=await Promise.all([page.waitForEvent('filechooser'),L.press(page,size,'#guestProjectsImport')]);
   assert.ok(chooser,'import opens the file picker');
   await dialog.waitFor({state:'detached'});
   // Following the link opens the draft itself.
   await L.press(page,size,'#guestTools');await L.press(page,size,'#guestProjects');
   await page.waitForFunction(()=>document.getElementById('guestProjectsList').getAttribute('aria-busy')==='false');
   await L.press(page,size,'#guestProjectsList a');
   await page.waitForFunction(()=>window.ACS?.guestWorkspace&&document.getElementById('acsGuestBanner').dataset.recovery==='complete'&&window.ACS.exportModel()?.meta?.name==='عمارة أبو فهد');
   assert.equal(page.url(),draftUrl);
   // From the draft, the main project is listed and linked back.
   await L.press(page,size,'#guestTools');await L.press(page,size,'#guestProjects');
   await page.waitForFunction(()=>document.getElementById('guestProjectsList').getAttribute('aria-busy')==='false');
   const back=await page.locator('#guestProjectsList > li').evaluateAll(items=>items.map(li=>({text:li.innerText,current:li.getAttribute('aria-current'),href:li.querySelector('a')?.getAttribute('href')||null})));
   assert.equal(back.length,2,size.name+': the draft lists both projects too');
   assert.match(back[0].text,/عمارة أبو فهد/);assert.equal(back[0].current,'true');
   assert.equal(back[1].href,'/?guest=1',size.name+': the draft links back to the main project');
   assert.match(back[1].text,/25 × 36 م · دور واحد/,size.name+': counts read as Arabic');
   await L.press(page,size,'#guestProjectsClose');
   // A second device, before its first save, describes what is on screen.
   const fresh=await L.guestContext(browser,size,ORIGIN);const device2=await L.openGuest(fresh.context,ORIGIN,'?guest=1');
   await device2.page.evaluate(()=>indexedDB.deleteDatabase('acs_guest_project_v2'));
   await L.press(device2.page,size,'#guestTools');await L.press(device2.page,size,'#guestProjects');
   await device2.page.waitForFunction(()=>document.getElementById('guestProjectsList').getAttribute('aria-busy')==='false');
   const only=await device2.page.locator('#guestProjectsList > li').allInnerTexts();
   assert.equal(only.length,1,size.name+': a new device lists only its own project');
   assert.match(only[0],/الفيلا التجريبية/);assert.match(only[0],/لم يُحفظ بعد|آخر حفظ/);assert.doesNotMatch(only[0],/مسودة فارغة/);
   await fresh.context.close();
   assert.deepEqual(root.errors,[]);assert.deepEqual(backend,[]);
   passed++;console.log('GUEST PROJECTS LIST '+size.name+': ok');
   await context.close();
  }
 }finally{await browser.close();}
 assert.equal(passed,2);console.log('PASS test_guest_projects_list (393x852 + 1440x900)');
}
run().catch(error=>{console.error(error);process.exit(1);});
