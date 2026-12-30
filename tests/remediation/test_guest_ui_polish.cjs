'use strict';
// First-day guest UI polish: four small, visible defects found on the live site
// (phone 393x852 and desktop 1440x900). The shipped page is served on a
// production-like origin with the real CSP; every backend request is aborted.
//  1. The isolated floor button must look selected and expose aria-pressed.
//  2. Layer visibility checkboxes and colour pickers need accessible names.
//  3. «إزالة السطح الافتراضي» must fit inside its button at phone width.
//  4. The guest revision dialog is centred and the light dialogs' titles are
//     readable (the dark side panel's muted h2 rule must not leak into them).
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const {leaveLanding,showResidential}=require('./lib_guest_browser.cjs');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
const MIME={'.jpg':'image/jpeg','.svg':'image/svg+xml','.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
const ORIGIN='https://acs-guest-polish.test';

function contrast(fg,bg){
 const lum=c=>{const [r,g,b]=c.match(/[\d.]+/g).slice(0,3).map(Number).map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4;});return .2126*r+.7152*g+.0722*b;};
 const [a,b]=[lum(fg),lum(bg)];return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
}
async function openModelTab(page,width){
 if(width<=820&&await page.locator('#panelToggle').getAttribute('aria-expanded')!=='true')await page.locator('#panelToggle').click();
 await page.locator('#acsTabModel').click();
 await page.locator('#floors [data-floor]').first().waitFor({state:'visible'});
}
async function floorStates(page){
 return page.locator('#floors [data-floor]').evaluateAll(buttons=>buttons.map(b=>({
  floor:b.dataset.floor,active:b.classList.contains('active'),pressed:b.getAttribute('aria-pressed'),
  background:getComputedStyle(b).backgroundColor})));
}
function assertSelected(states,floor,stage){
 const active=states.filter(s=>s.active);
 assert.deepEqual(active.map(s=>s.floor),[floor],stage+': exactly one floor is selected');
 for(const s of states)assert.equal(s.pressed,String(s.floor===floor),stage+': aria-pressed mirrors the selection for '+s.floor);
 const selected=states.find(s=>s.floor===floor),other=states.find(s=>s.floor!==floor);
 assert.notEqual(selected.background,other.background,stage+': the selected floor is visibly different');
}

async function run(){
 const browser=await PW.launch();let passed=0;
 try{
  for(const width of [393,1440]){
   const context=await browser.newContext({viewport:{width,height:width===393?852:900}});
   context.setDefaultTimeout(30000);
   const page=await context.newPage(),errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await context.route('**/*',async route=>{
    const url=new URL(route.request().url());
    if(url.origin!==ORIGIN||/^\/(?:v1|auth|rest|functions)(?:\/|$)/.test(url.pathname))return route.abort();
    const file=path.resolve(PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
    if(!file.startsWith(PUB+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({status:200,headers:{'content-type':MIME[path.extname(file)]||'application/octet-stream','content-security-policy':CSP,'x-content-type-options':'nosniff'},body:fs.readFileSync(file)});
   });
   await page.goto(ORIGIN+'/');
   await page.waitForFunction(()=>window.ACS?.guestWorkspace&&window.ACS.exportModel());
   await page.waitForFunction(()=>document.getElementById('acsGuestBanner').dataset.recovery==='complete');
   await leaveLanding(page);   // the visitor's landing (picture and plan) is left by its ✕

   // 0 · on a desktop each 3D tool says its name in words under its icon (outside check 2026-12-29:
   // only a slow mouse learnt it). On a phone the same words are in the tools sheet.
   // The last with wider letters: a device brings its own Arabic font, and GitHub's own put a button on a second row.
   if(width===1440)for(const [w,h,letters] of [[1440,900],[1366,768],[1366,768,'"DejaVu Sans"']]){
    await page.setViewportSize({width:w,height:h});
    await page.evaluate(f=>f?document.documentElement.style.setProperty('--ui-font',f):document.documentElement.style.removeProperty('--ui-font'),letters||'');
    const bar=await page.locator('#camBar').evaluate(bar=>{const r=n=>{const b=n.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom].map(Math.round);};
     return {bar:r(bar),panel:r(document.getElementById('left')),banner:r(document.getElementById('acsGuestBanner')),
      tools:[...bar.querySelectorAll('button')].map(b=>{const l=b.querySelector('.cam-label');return {words:l.innerText.trim(),label:l.checkVisibility()?r(l):null,button:r(b)};})};});
    assert.equal(bar.tools.length,12);
    for(const t of bar.tools){
     assert.ok(t.words&&t.label,w+': the tool is named in words: '+JSON.stringify(t));
     assert.ok(t.label[0]>=t.button[0]-1&&t.label[2]<=t.button[2]+1&&t.label[3]<=t.button[3]+1,w+': its name fits its button: '+JSON.stringify(t));
     assert.ok(t.button[2]-t.button[0]>=44&&t.button[3]-t.button[1]>=44&&t.button[1]===bar.tools[0].button[1],w+': one row of full-size buttons: '+JSON.stringify(t));
    }
    assert.ok(bar.bar[0]>=0&&bar.bar[2]<=bar.panel[0]&&bar.bar[1]>=bar.banner[3],w+': the row is clear of the panel and of the banner: '+JSON.stringify([bar.bar,bar.panel,bar.banner]));
    const length=await page.locator('#measHUD').evaluate(n=>{n.style.display='block';const top=n.getBoundingClientRect().top;n.style.display='';return top;});
    assert.ok(length>=bar.bar[3],w+': a measured length does not cover the tools: '+length);
    passed++;
   }
   if(width===1440){await page.setViewportSize({width,height:900});await page.evaluate(()=>document.documentElement.style.removeProperty('--ui-font'));}

   // 1 · floor selection is visible and announced, through both entry points.
   await openModelTab(page,width);
   assertSelected(await floorStates(page),'all',width+' initial');
   await page.locator('#floors [data-floor="F1"]').click();
   assertSelected(await floorStates(page),'F1',width+' panel floor');
   if(width<=820)await page.locator('#projectPanelClose').click();
   await page.locator('#guestViewToggle').click();   // «الواجهة» returns to all floors
   await openModelTab(page,width);
   assertSelected(await floorStates(page),'all',width+' banner exterior');
   passed++;

   // 2 · every layer control has a name a screen reader can say.
   const layers=await page.locator('#layers .lay').evaluateAll(rows=>rows.map(row=>{
    const [box,colour]=row.querySelectorAll('input');const name=row.querySelector('.nm').textContent.trim();
    return {name,box:box.getAttribute('aria-label'),colour:colour.getAttribute('aria-label')};}));
   assert.ok(layers.length>=4,'the sample has its layer rows');
   for(const row of layers){
    assert.ok(row.box&&row.box.includes(row.name),'checkbox is named after its layer: '+row.name);
    assert.ok(row.colour&&row.colour.includes(row.name),'colour picker is named after its layer: '+row.name);
   }
   const snapshot=await page.locator('#layers').ariaSnapshot();
   assert.doesNotMatch(snapshot,/- checkbox \[checked\]\s*$/m,'no unnamed checkbox remains');
   // Audit A11Y-10: with a mouse too, each switch and colour answers in at least 24 × 24 px.
   const targets=await page.locator('#layers .lay').evaluateAll(rows=>rows.map(row=>{
    const box=row.querySelector('input[type=checkbox]'),area=n=>{const r=n.getBoundingClientRect();return [r.width,r.height];};
    return {name:row.querySelector('.nm').textContent.trim(),box:area(box.closest('label')||box),colour:area(row.querySelector('input[type=color]'))};}));
   for(const row of targets)for(const part of ['box','colour'])
    assert.ok(row[part][0]>=23.5&&row[part][1]>=23.5,width+': the '+part+' of '+row.name+' is '+row[part].join(' × '));
   // On a mouse the 15 px box sits in its 24 px label: a press beside it, in the label, switches it.
   const first=page.locator('#layers .lay').first(),box=first.locator('input[type=checkbox]');
   await first.scrollIntoViewIfNeeded();
   const corner=await first.evaluate(row=>{const box=row.querySelector('input[type=checkbox]'),r=box.closest('label').getBoundingClientRect(),inner=box.getBoundingClientRect();
    const x=r.left+1,y=r.top+1;return {x,y,outside:x<inner.left||y<inner.top,hit:document.elementFromPoint(x,y)===box.closest('label')};});
   if(width>=1024)assert.ok(corner.outside,'on a desktop the box is smaller than its area: '+JSON.stringify(corner));
   if(corner.outside){
    assert.ok(corner.hit,'the corner of the area is the box\'s label: '+JSON.stringify(corner));
    const was=await box.isChecked();
    await page.mouse.click(corner.x,corner.y);assert.equal(await box.isChecked(),!was,width+': a press beside the box switches it');
    await page.mouse.click(corner.x,corner.y);assert.equal(await box.isChecked(),was);
   }
   passed++;

   // 3 · the roof control's label stays inside its button.
   const spill=await page.locator('#localRoofToggle').evaluate(button=>{
    const range=document.createRange();range.selectNodeContents(button);
    const text=range.getBoundingClientRect(),box=button.getBoundingClientRect();
    return {text:[text.left,text.right],box:[box.left,box.right],height:box.height};});
   assert.ok(spill.text[0]>=spill.box[0]-1&&spill.text[1]<=spill.box[1]+1,width+': roof label fits its button '+JSON.stringify(spill));
   assert.ok(spill.height>=44,'roof control keeps a 44px target');
   passed++;
   if(width<=820)await page.locator('#projectPanelClose').click();

   // 4 · dialogs: centred revision dialog, readable titles. The free revision is the residential
   // sample's (the villa shown first has none), so the visitor opens that sample first.
   await showResidential(page);
   await page.locator('#guestTools').click();
   await page.locator('#guestReviseExisting').click();
   const revise=await page.locator('#guestRevisionDialog').evaluate(dialog=>{
    const r=dialog.getBoundingClientRect(),title=document.getElementById('guestRevisionTitle'),s=getComputedStyle(title);
    return {left:r.left,right:innerWidth-r.right,top:r.top,bottom:innerHeight-r.bottom,fg:s.color,bg:getComputedStyle(dialog).backgroundColor,size:parseFloat(s.fontSize)};});
   assert.ok(Math.abs(revise.left-revise.right)<=2,width+': revision dialog is horizontally centred '+JSON.stringify(revise));
   assert.ok(Math.abs(revise.top-revise.bottom)<=2,width+': revision dialog is vertically centred '+JSON.stringify(revise));
   assert.ok(contrast(revise.fg,revise.bg)>=4.5,width+': revision title contrast '+contrast(revise.fg,revise.bg).toFixed(2));
   assert.ok(revise.size>=16,width+': revision title is a heading, not 12px muted text');
   await page.locator('#guestCancelRevision').click();
   await page.locator('#guestPlan').click();
   const plan=await page.locator('#guestPlanDialog').evaluate(dialog=>{
    const s=getComputedStyle(document.getElementById('guestPlanTitle'));
    return {fg:s.color,bg:getComputedStyle(dialog).backgroundColor,styled:!!document.getElementById('guestPlanStyle')?.sheet,
     shown:getComputedStyle(dialog).visibility};});
   assert.ok(contrast(plan.fg,plan.bg)>=4.5,width+': plan title contrast '+contrast(plan.fg,plan.bg).toFixed(2));
   // Final audit 2026-12-11 (UX-1): the plan's style loads with the page, so the dialog never opens unstyled.
   assert.deepEqual([plan.styled,plan.shown],[true,'visible'],width+': the plan dialog opens styled');
   // The whole floor in view, the numbered rooms named in a key that opens, and no line
   // of text under the buttons (owner's phone 2026-12-01: the key once squeezed both).
   const layout=()=>page.locator('#guestPlanDialog').evaluate(()=>{
    const box=id=>document.querySelector(id).getBoundingClientRect(),svg=box('#guestPlanViewport svg'),view=box('#guestPlanViewport');
    const text=document.getElementById('guestPlanDetails'),footer=box('#guestPlanDialog footer');
    return {svg:[svg.top,svg.bottom,svg.height],view:[view.top,view.bottom],textFits:text.scrollHeight<=text.clientHeight+1,textAbove:box('#guestPlanDetails').bottom<=footer.top+1,
     key:document.querySelector('#guestPlanKey summary')?.textContent,keyText:document.querySelector('#guestPlanKey p')?.textContent,open:document.getElementById('guestPlanKey').open};});
   let shown=await layout();
   assert.ok(shown.svg[0]>=shown.view[0]-1&&shown.svg[1]<=shown.view[1]+1&&shown.svg[2]>100,width+': the whole floor is in view '+JSON.stringify(shown));
   assert.ok(shown.textFits&&shown.textAbove,width+': the plan\'s note is whole and above the buttons '+JSON.stringify(shown));
   assert.match(shown.key,/^أسماء الفراغات المرقّمة \(\d+\)/,width+': one line names the key');assert.equal(shown.open,false);
   assert.ok(/(^|· )S2 الدرج المشترك( ·|$)/.test(shown.keyText),width+': the stair, numbered only on the drawing, is named in the key: '+shown.keyText);
   await page.locator('#guestPlanKey summary').click();shown=await layout();
   assert.equal(shown.open,true);assert.ok(shown.svg[0]>=shown.view[0]-1&&shown.svg[1]<=shown.view[1]+1,width+': opened, the floor still fits '+JSON.stringify(shown));
   await page.locator('#guestPlanClose').click();
   passed++;

   assert.deepEqual(errors,[],'no page errors');
   await context.close();
   console.log('GUEST UI POLISH '+width+': ok');
  }
 }finally{await browser.close();}
 console.log('PASS test_guest_ui_polish ('+passed+' checks)');
}
run().catch(error=>{console.error(error);process.exit(1);});
