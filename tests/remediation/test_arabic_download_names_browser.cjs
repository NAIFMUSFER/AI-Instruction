'use strict';
// Round 5 (2026-12-07): an owner who named the project «فيلا العدة 3» saved
// «ACS-qyas-alada-fila-3-V1-plan-all-floors.pdf», the name read back in Latin letters.
// Real Chromium, its locale UTF-8 as on an owner's computer or phone, saves a blob
// link the way connected-workspace.mjs saves an approved export (exportFileName with
// fileProject()'s projectName, then download()'s savedFileName) and the way
// plan-upload.mjs saves the owner's own uploaded plan:
//   · as Windows: the file is saved under the owner's Arabic name, with its extension;
//   · as desktop Linux (this runner's own user agent), where Chromium drops an Arabic
//     name when the locale is not UTF-8 (live 2026-11-30): the ASCII name, as before;
//   · and with the locale unset, the Linux names still arrive whole (not «download»).
// Round 5 (coordinator, 2026-12-07): where the name is Arabic the words after it are Arabic
// too («ACS-فيلا-العدة-3-V1-مخطط-كل-الأدوار.pdf», «…-المجسم.glb», «…-المصمم-المخططات.pdf»),
// and a visitor's warehouse plan is named for the warehouse and its floor, never «apartment»
// (guest-floor-plan.mjs guestPlanFileName); the Linux names keep their English words.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const PUB=path.resolve(__dirname,'../../public');
const ORIGIN='https://acs-download-names.test';
const WINDOWS='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const PAGE='<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><title>names</title><body></body></html>';

async function saved(browser,windows){
 const context=await browser.newContext({acceptDownloads:true});
 await context.route('**/*',route=>{
  const url=new URL(route.request().url());
  if(url.origin!==ORIGIN)return route.abort();
  if(url.pathname==='/')return route.fulfill({status:200,headers:{'content-type':'text/html; charset=utf-8'},body:PAGE});
  // The naming modules and what they import (file-names.mjs reads the floor's name from
  // core/plan-labels.mjs; guest-floor-plan.mjs also imports render/staging-plan.mjs, and
  // through it the list of pieces, generated/object-library.mjs).
  const file=path.join(PUB,path.normalize(url.pathname));
  if(/^\/app\/(?:ui|core|render|generated)\/[\w-]+\.mjs$/.test(url.pathname)&&file.startsWith(PUB+path.sep)&&fs.existsSync(file))
   return route.fulfill({status:200,headers:{'content-type':'text/javascript; charset=utf-8'},body:fs.readFileSync(file)});
  return route.fulfill({status:404,body:''});
 });
 const page=await context.newPage();
 if(windows){
  // The whole of what a Windows browser says about itself: its user agent, navigator.platform
  // and its client hints (a user agent alone leaves navigator.platform «Linux x86_64»).
  const cdp=await context.newCDPSession(page);
  await cdp.send('Emulation.setUserAgentOverride',{userAgent:WINDOWS,platform:'Win32',
   userAgentMetadata:{platform:'Windows',platformVersion:'15.0.0',architecture:'x86',model:'',mobile:false,
    brands:[{brand:'Chromium',version:'131'}]}});
 }
 await page.goto(ORIGIN+'/');
 assert.equal(await page.evaluate(()=>[navigator.platform,navigator.userAgentData?.platform].join(' ')),
  windows?'Win32 Windows':'Linux x86_64 Linux','the system the page sees');
 const out={};
 for(const which of ['export','floor','model','designer','visitor','upload']){
  const wait=page.waitForEvent('download');wait.catch(()=>{});   // a page error below is the one reported
  const named=await page.evaluate(async which=>{
   const N=await import('/app/ui/file-names.mjs');
   const project=N.projectName('فيلا العدة 3','8640ad7d-c889');
   const make={
    export:()=>N.exportFileName({format:'pdf',version:1,level:'all',ext:'.pdf',project}),
    floor:()=>N.exportFileName({format:'svg',version:1,level:0,ext:'.svg',project}),
    model:()=>N.exportFileName({format:'glb',version:1,project}),
    designer:()=>N.designerFileName({name:'plans.pdf',version:1,project}),
    visitor:async()=>(await import('/app/ui/guest-floor-plan.mjs')).guestPlanFileName({meta:{name:'',type:'warehouse'},levels:[{index:0,kind:'occupied'}]},0),
    upload:()=>'مخطط الفيلا.pdf',
   }[which];
   const name=await make();
   const url=URL.createObjectURL(new Blob(['%PDF-1.4\n'],{type:'application/pdf'}));
   const a=document.createElement('a');a.href=url;a.download=N.savedFileName(name,'ACS-plan-source');
   document.body.append(a);a.click();a.remove();
   return a.download;
  },which);
  const file=await wait;
  out[which]={named,saved:file.suggestedFilename()};
 }
 await context.close();
 return out;
}

(async()=>{
 const utf8=await PW.launch({env:{...process.env,LANG:'C.UTF-8',LC_ALL:'C.UTF-8'}});
 try{
  const windows=await saved(utf8,true);
  const asNamed=name=>({named:name,saved:name});
  assert.deepEqual(windows,{
   export:asNamed('ACS-فيلا-العدة-3-V1-مخطط-كل-الأدوار.pdf'),
   floor:asNamed('ACS-فيلا-العدة-3-V1-مخطط-الدور-الأرضي.svg'),
   model:asNamed('ACS-فيلا-العدة-3-V1-المجسم.glb'),
   designer:asNamed('ACS-فيلا-العدة-3-V1-المصمم-المخططات.pdf'),
   visitor:asNamed('ACS-مستودع-مخطط-الدور-الأرضي.svg'),
   upload:asNamed('مخطط الفيلا.pdf'),
  },'as Windows: the owner\'s Arabic names, with Arabic words after them, saved as named');
  console.log('PASS: as Windows, Chromium saves «'+windows.export.saved+'» and «'+windows.upload.saved+'»');
  const linux=await saved(utf8,false);
  const same=name=>({named:name,saved:name});
  assert.deepEqual(linux,{
   export:same('ACS-fila-alada-3-V1-plan-all-floors.pdf'),
   floor:same('ACS-fila-alada-3-V1-L0.svg'),
   model:same('ACS-fila-alada-3-V1-model.glb'),
   designer:same('ACS-fila-alada-3-V1-designer-plans.pdf'),
   visitor:same('ACS-warehouse-L0.svg'),
   upload:same('ACS-plan-source.pdf'),
  },'as desktop Linux: the ASCII names, their words in English');
  console.log('PASS: as desktop Linux, the ASCII names «'+linux.export.saved+'» and «'+linux.upload.saved+'»');
 }finally{await utf8.close();}
 const env={...process.env};delete env.LANG;delete env.LC_ALL;delete env.LC_CTYPE;
 const bare=await PW.launch({env});
 try{
  const linux=await saved(bare,false);
  assert.equal(linux.export.saved,'ACS-fila-alada-3-V1-plan-all-floors.pdf','no locale: still the whole name, never «download»');
  assert.equal(linux.upload.saved,'ACS-plan-source.pdf');
  console.log('PASS: with no locale set, the Linux names still arrive whole');
 }finally{await bare.close();}
})().catch(error=>{console.error(error);process.exit(1);});
