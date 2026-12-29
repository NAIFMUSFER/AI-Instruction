import assert from 'node:assert/strict';
import fs from 'node:fs';
import {asciiFileName,buildingFileName,designerFileName,designerWhat,exportFileName,fileWord,floorWords,keepsArabicNames,projectName,projectSlug,savedFileName} from '../../public/app/ui/file-names.mjs';
import {guestPlanFileName} from '../../public/app/ui/guest-floor-plan.mjs';

// Live 2026-11-30 (builds 2e48218 and f89d903): every approved export, the review
// file, each album image and the video were saved as «download», with no
// extension, while the status line showed the Arabic name: Chromium on a system
// whose locale is not UTF-8 drops a blob link's Arabic `download` name (verified
// with LANG unset, headless and new headless; an ASCII name survives). Where the
// browser may drop Arabic (round 5: desktop Linux), every file the connected
// workspace saves is named in ASCII and keeps its extension. The
// names as Chromium saves them are checked in test_connected_workspace_browser.cjs
// (each export button), test_photoreal_browser.cjs and
// test_photoreal_album_video_browser.cjs (the images; the video tour was
// withdrawn on 2026-12-01).

// What no saved name may hold: what Windows refuses, control characters, hidden marks.
const BAD_MARKS=/[\\/:*?"<>|\u0000-\u001F\u007F-\u009F\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]/;

// ── the approved exports: «ACS-V1-plan-all-floors.pdf» and the rest ─────────
const exported=[['pdf',0,'.pdf'],['svg',0,'.svg'],['svg','all','.svg'],['dxf',0,'.dxf'],['dxf','all','.dxf'],['ifc',0,'.ifc'],['gltf',0,'.gltf'],['obj',0,'.zip'],['review',0,'.json']]
  .map(([format,level,ext])=>exportFileName({format,version:1,level,ext}));
assert.deepEqual(exported,['ACS-V1-plan-all-floors.pdf','ACS-V1-L0.svg','ACS-V1-all-floors.svg','ACS-V1-L0.dxf','ACS-V1-all-floors.dxf','ACS-V1.ifc','ACS-V1-model.gltf','ACS-V1-model.zip','ACS-V1-review.json']);
assert.equal(new Set(exported).size,exported.length,'one name per export');
assert.equal(exportFileName({format:'svg',version:12,level:2,ext:'.svg'}),'ACS-V12-L2.svg','the floor shown');
assert.equal(exportFileName({format:'dxf',version:3,level:-1,ext:'.dxf'}),'ACS-V3-L-1.dxf','a basement too');
assert.equal(exportFileName({format:'gltf',level:0,ext:'.gltf'}),'ACS-model.gltf','no version known: still named and typed');
assert.equal(exportFileName({format:'pdf',version:1}),'ACS-V1-plan-all-floors.pdf','the extension from the format when the server gives none');
console.log('PASS: the approved exports are named «ACS-V1-L0.svg», «ACS-V1-plan-all-floors.pdf» … with their extension');

// ── the project in every name (launch test 2026-12-06, L3-15) ────────────
// Every project saved «ACS-V1-plan-all-floors.pdf» or «plans.pdf», so two projects' files
// overwrote each other or became «(1)». The project's name, in Latin letters, follows «ACS».
for(const [name,want] of [
  ['قياس-العدة-فيلا-3','qyas-alada-fila-3'],            // the villa approved in the launch test
  ['إطلاق2-مستودع','itlaq2-mstuda'],
  ['QA عمارة الزاوية','qa-amara-alzawia'],
  ['فيلا ٣','fila-3'],                                   // Arabic-Indic digits
  ['شُقَق الرياض','shqq-alryad'],                         // harakat dropped
  ['Villa  Riyadh / 2026','villa-riyadh-2026'],
]){
  const slug=projectSlug(name,'8640ad7d-c889');
  assert.equal(slug,want,name);
  assert.ok(/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug),'ASCII words: '+slug);
}
assert.equal(projectSlug('!!!','8640ad7d-c889-4f14'),'8640ad7d','a name with nothing to write: the project id');
assert.equal(projectSlug('',''),'','no project known: no slug');
assert.ok(projectSlug('مشروع '.repeat(20)).length<=40,'at most 40 characters, cut between words');
assert.ok(!projectSlug('مشروع '.repeat(20)).endsWith('-'));
const villa=projectSlug('قياس-العدة-فيلا-3');
assert.equal(exportFileName({format:'pdf',version:1,level:'all',ext:'.pdf',project:villa}),'ACS-qyas-alada-fila-3-V1-plan-all-floors.pdf');
assert.equal(exportFileName({format:'svg',version:1,level:0,ext:'.svg',project:villa}),'ACS-qyas-alada-fila-3-V1-L0.svg');
assert.equal(exportFileName({format:'ifc',version:2,level:0,ext:'.ifc',project:villa}),'ACS-qyas-alada-fila-3-V2.ifc');
assert.notEqual(exportFileName({format:'pdf',version:1,ext:'.pdf',project:projectSlug('إطلاق2-مستودع')}),
  exportFileName({format:'pdf',version:1,ext:'.pdf',project:villa}),'two projects never share a name');
// The designer's own files (step ٣) say «designer», so they are never taken for the approved set.
assert.equal(designerFileName({name:'booklet.pdf',version:1,project:villa}),'ACS-qyas-alada-fila-3-V1-designer-booklet.pdf');
assert.equal(designerFileName({name:'plans.pdf',version:1,project:villa}),'ACS-qyas-alada-fila-3-V1-designer-plans.pdf');
assert.equal(designerFileName({name:'plans.dxf',version:1,project:villa}),'ACS-qyas-alada-fila-3-V1-designer-plans.dxf');
assert.equal(designerFileName({name:'model.glb',version:1,project:villa}),'ACS-qyas-alada-fila-3-V1-designer-model.glb');
assert.equal(designerFileName({name:'report.txt',version:1,project:villa}),'ACS-qyas-alada-fila-3-V1-designer-report.txt');
assert.equal(designerFileName({name:'plan_L0.png'}),'ACS-designer-plan_L0.png','no project or version known: still marked');
assert.equal(designerFileName({name:'مخطط.pdf',project:villa}),'ACS-qyas-alada-fila-3-designer-file.pdf','an Arabic file name');
for(const name of ['plans.pdf','plans.dxf','model.glb','report.txt'])
  assert.notEqual(designerFileName({name,version:1,project:villa}).replace('-designer',''),designerFileName({name,version:1,project:villa}));
console.log('PASS: where Arabic may be dropped, every saved file carries the project in Latin letters, and the designer\'s files say «designer»');

// ── any other name: ASCII, the extension kept ─────────────────────────────
for(const [name,fallback,want] of [
  ['plans.pdf',undefined,'plans.pdf'],                                         // the designer's files, as they are
  ['model.glb',undefined,'model.glb'],
  ['مخطط الفيلا.pdf','ACS-plan-source','ACS-plan-source.pdf'],                // the owner's upload, Arabic
  ['مخطط 2.PDF','ACS-plan-source','ACS-plan-source-2.pdf'],
  ['villa plan (final).png',undefined,'villa-plan-final.png'],
  ['تقرير-التصميم.txt',undefined,'ACS-file.txt'],
  ['صورة-تخيلية-front-نهار-2026-11-30.png','ACS-AI-render','ACS-AI-render-front-2026-11-30.png'],
  ['a/b\\c:d.dxf',undefined,'a-b-c-d.dxf'],
  ['',undefined,'ACS-file'],
]){
  const got=asciiFileName(name,fallback);
  assert.equal(got,want,name);
  assert.ok(/^[A-Za-z0-9._-]+$/.test(got),'ASCII only: '+got);
}
console.log('PASS: any other saved name is ASCII, keeps its extension, and an Arabic one says ACS');

// ── round 5: the owner's own Arabic name, where the browser keeps it ─────
// The owner named the project «فيلا العدة 3» and saved «ACS-qyas-alada-fila-3-V1-…»: the
// name read back in Latin letters. Only Chromium on desktop Linux drops an Arabic
// `download` name (when the locale is not UTF-8), so there, and with no browser known
// (this test, in Node), the ASCII names above stay; everywhere else the file is named
// with the project's own words.
assert.equal(keepsArabicNames(),false,'no browser known: the ASCII name');
assert.equal(keepsArabicNames(null),false);
for(const [nav,keeps,what] of [
  [{userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',platform:'Win32'},true,'Windows'],
  [{userAgent:'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15',platform:'MacIntel'},true,'macOS'],
  [{userAgent:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1',platform:'iPhone'},true,'an iPhone'],
  [{userAgent:'Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',platform:'Linux armv81'},true,'Android (its platform says Linux)'],
  [{userAgent:'Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',platform:'Linux x86_64'},true,'ChromeOS'],
  [{userAgent:'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/131.0.0.0 Safari/537.36',platform:'Linux x86_64'},false,'desktop Linux'],
  [{userAgent:'',userAgentData:{platform:'Linux'}},false,'desktop Linux, by its client hints'],
  [{userAgent:'Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0',platform:'Linux x86_64'},false,'Firefox on Linux'],
])assert.equal(keepsArabicNames(nav),keeps,what);

for(const [name,want] of [
  ['فيلا العدة 3','فيلا-العدة-3'],
  ['قياس-العدة-فيلا-3','قياس-العدة-فيلا-3'],
  ['QA عمارة الزاوية','QA-عمارة-الزاوية'],
  ['ﻓﻴﻼ ٣','فيلا-٣'],                                    // presentation forms read as letters
  ['شُقَق  الرياض / 2026','شُقَق-الرياض-2026'],            // as written, separators one dash
  ['\u202Eفيلا\u200F العدة','فيلا-العدة'],                  // no direction marks
]){
  const got=projectName(name,'8640ad7d-c889',true);
  assert.equal(got,want,name);
  if(!/[A-Za-z]/.test(name))assert.doesNotMatch(got,/[A-Za-z]/,'no Latin spelling of an Arabic name: '+got);
}
assert.equal(projectName('!!!','8640ad7d-c889-4f14',true),'8640ad7d','a name with nothing to write: the project id');
assert.ok([...projectName('مشروع '.repeat(20),'',true)].length<=40,'at most 40 characters, cut between words');
assert.equal(projectName('فيلا العدة 3','',false),'fila-alada-3','where Arabic may be dropped: Latin letters');
const arabicVilla=projectName('فيلا العدة 3','',true);
// (The words after the name are Arabic too: the next section.)
assert.equal(exportFileName({format:'pdf',version:1,level:'all',ext:'.pdf',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V1-مخطط-كل-الأدوار.pdf');
assert.equal(exportFileName({format:'svg',version:1,level:0,ext:'.svg',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V1-مخطط-الدور-الأرضي.svg');
assert.equal(exportFileName({format:'dxf',version:2,level:'all',ext:'.dxf',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V2-مخطط-كل-الأدوار.dxf');
assert.equal(exportFileName({format:'ifc',version:2,level:0,ext:'.ifc',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V2.ifc');
assert.equal(exportFileName({format:'review',version:2,level:0,ext:'.json',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V2-ملف-المراجعة.json');
assert.equal(designerFileName({name:'booklet.pdf',version:1,project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V1-المصمم-كتيّب-البناء.pdf');
assert.equal(designerFileName({name:'plans.pdf',version:1,project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V1-المصمم-المخططات.pdf');
assert.equal(designerFileName({name:'report.txt',version:1,project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V1-المصمم-التقرير.txt');
assert.equal(designerFileName({name:'مخطط.pdf',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-المصمم-مخطط.pdf','an Arabic file name, kept');
assert.notEqual(exportFileName({format:'pdf',version:1,ext:'.pdf',project:projectName('إطلاق2-مستودع','',true),arabic:true}),
  exportFileName({format:'pdf',version:1,ext:'.pdf',project:arabicVilla,arabic:true}),'two projects never share a name');
console.log('PASS: where the browser keeps Arabic, a saved file carries the project\'s own Arabic name («ACS-فيلا-العدة-3-V1-مخطط-كل-الأدوار.pdf»)');

// ── round 5: the words after an Arabic name are Arabic too ────────────────
// «ACS-فيلا-العدة-3-V1-plan-all-floors.pdf» mixed the owner's Arabic with English words;
// where the name is Arabic, the file says what it is in Arabic. Where the browser may drop
// Arabic (desktop Linux), the Latin name keeps its English words, as above.
const LATIN=/[A-Za-z]/;
const arabicNames={
 'plan-all-floors pdf':exportFileName({format:'pdf',version:1,ext:'.pdf',project:arabicVilla,arabic:true}),
 'ground floor svg':exportFileName({format:'svg',version:1,level:0,ext:'.svg',project:arabicVilla,arabic:true}),
 'first floor dxf':exportFileName({format:'dxf',version:1,level:1,ext:'.dxf',project:arabicVilla,arabic:true}),
 'basement svg':exportFileName({format:'svg',version:1,level:-1,ext:'.svg',project:arabicVilla,arabic:true}),
 'roof deck svg':exportFileName({format:'svg',version:1,level:3,ext:'.svg',roof:true,project:arabicVilla,arabic:true}),
 'model gltf':exportFileName({format:'gltf',version:1,level:0,ext:'.gltf',project:arabicVilla,arabic:true}),
 'model glb':exportFileName({format:'glb',version:1,project:arabicVilla,arabic:true}),
 'still png':exportFileName({format:'png',version:1,project:arabicVilla,arabic:true}),
 'review json':exportFileName({format:'review',version:1,ext:'.json',project:arabicVilla,arabic:true}),
 'designer plans':designerFileName({name:'plans.pdf',version:1,project:arabicVilla,arabic:true}),
 'designer model':designerFileName({name:'model.glb',version:1,project:arabicVilla,arabic:true}),
 'designer floor':designerFileName({name:'plan_L1.png',version:1,project:arabicVilla,arabic:true}),
 'designer view':designerFileName({name:'view_2.png',version:1,project:arabicVilla,arabic:true}),
 'designer still':designerFileName({name:fileWord('snapshot',true)+'.png',version:1,project:arabicVilla,arabic:true}),
};
assert.deepEqual(arabicNames,{
 'plan-all-floors pdf':'ACS-فيلا-العدة-3-V1-مخطط-كل-الأدوار.pdf',
 'ground floor svg':'ACS-فيلا-العدة-3-V1-مخطط-الدور-الأرضي.svg',
 'first floor dxf':'ACS-فيلا-العدة-3-V1-مخطط-الدور-الأول.dxf',
 'basement svg':'ACS-فيلا-العدة-3-V1-مخطط-القبو.svg',
 'roof deck svg':'ACS-فيلا-العدة-3-V1-مخطط-السطح.svg',
 'model gltf':'ACS-فيلا-العدة-3-V1-المجسم.gltf',
 'model glb':'ACS-فيلا-العدة-3-V1-المجسم.glb',
 'still png':'ACS-فيلا-العدة-3-V1-لقطة.png',
 'review json':'ACS-فيلا-العدة-3-V1-ملف-المراجعة.json',
 'designer plans':'ACS-فيلا-العدة-3-V1-المصمم-المخططات.pdf',
 'designer model':'ACS-فيلا-العدة-3-V1-المصمم-المجسم.glb',
 'designer floor':'ACS-فيلا-العدة-3-V1-المصمم-مخطط-الدور-الأول.png',
 'designer view':'ACS-فيلا-العدة-3-V1-المصمم-منظور-2.png',
 'designer still':'ACS-فيلا-العدة-3-V1-المصمم-لقطة.png',
});
for(const [what,name] of Object.entries(arabicNames)){
  const stem=name.slice(0,name.lastIndexOf('.'));
  assert.doesNotMatch(stem.replace(/^ACS-/,'').replace(/-V\d+/,''),LATIN,what+': no English word after an Arabic name: '+name);
  assert.doesNotMatch(name,BAD_MARKS,what+': safe on every system: '+name);
}
assert.equal(new Set(Object.values(arabicNames)).size,Object.keys(arabicNames).length,'one name per file');
assert.equal(designerFileName({name:'variant_b.png',version:1,project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V1-المصمم-variant_b.png','a file the designer named otherwise keeps its own name');
for(const [stem,want] of [['plans','المخططات'],['model','المجسم'],['report','التقرير'],['program','برنامج-المشروع'],['building','نموذج-المبنى'],
  ['site_plan','مخطط-الموقع'],['plan_L0','مخطط-الدور-الأرضي'],['plan_L2','مخطط-الدور-الثاني'],['section_a','مقطع-a'],['elevation_N','الواجهة-الشمالية'],['elevation_W','الواجهة-الغربية'],['view_1','منظور-1'],['notes','']])
  assert.equal(designerWhat(stem),want,stem);
assert.equal(fileWord('manifest',true),'إيصال-الملف');assert.equal(fileWord('manifest',false),'manifest');
assert.equal(floorWords('all',{arabic:true}),'مخطط-كل-الأدوار');assert.equal(floorWords(2,{arabic:false}),'L2');
assert.equal(floorWords(4,{roof:true,arabic:false}),'L4','the Latin name of a roof deck: its level, as before');
// The Latin names are what they were.
assert.deepEqual([
  exportFileName({format:'pdf',version:1,ext:'.pdf',project:'fila-alada-3',arabic:false}),
  exportFileName({format:'svg',version:1,level:3,ext:'.svg',roof:true,project:'fila-alada-3',arabic:false}),
  exportFileName({format:'glb',version:1,project:'fila-alada-3',arabic:false}),
  exportFileName({format:'png',version:1,project:'fila-alada-3',arabic:false}),
  designerFileName({name:'plans.pdf',version:1,project:'fila-alada-3',arabic:false}),
  designerFileName({name:'snapshot.png',version:1,project:'fila-alada-3',arabic:false}),
],['ACS-fila-alada-3-V1-plan-all-floors.pdf','ACS-fila-alada-3-V1-L3.svg','ACS-fila-alada-3-V1-model.glb','ACS-fila-alada-3-V1-snapshot.png',
  'ACS-fila-alada-3-V1-designer-plans.pdf','ACS-fila-alada-3-V1-designer-snapshot.png']);
assert.equal(exportFileName({format:'png'}),'ACS-snapshot.png','a still with nothing known: still named «ACS»');
console.log('PASS: where the name is Arabic, the words after it are Arabic («…-V1-مخطط-كل-الأدوار.pdf», «…-المجسم.glb», «…-المصمم-المخططات.pdf»); the Latin names keep their English words');

// ── round 5: the visitor's files are named as the signed-in files are ─────
// Every visitor's plan was saved «apartment-floor-N.svg», a warehouse's and a villa's too;
// the still was «acs-لقطة.png» and the project «acs-guest-model.json». Each is now named by
// the building (its name, or what it is) and, for a plan, its floor.
assert.equal(buildingFileName({type:'warehouse'},true),'مستودع');
assert.equal(buildingFileName({type:'warehouse'},false),'warehouse');
assert.equal(buildingFileName({type:'villa'},true),'فيلا');
assert.equal(buildingFileName({type:'residential'},false),'residential-building');
assert.equal(buildingFileName({},true),'مبنى','a building of no known type');
assert.equal(buildingFileName({name:'مستودع تجريبي',type:'warehouse'},true),'مستودع-تجريبي','its own name first');
assert.equal(buildingFileName({name:'مستودع تجريبي',type:'warehouse'},false),'mstuda-tjribi');
const warehouse={meta:{type:'warehouse'},levels:[{index:0,kind:'occupied'}]};
const guestVilla={meta:{name:'فيلا تجريبية',type:'villa'},levels:[{index:0},{index:1},{index:2,kind:'roof'}]};
assert.equal(guestPlanFileName(warehouse,0,true),'ACS-مستودع-مخطط-الدور-الأرضي.svg');
assert.equal(guestPlanFileName(warehouse,0,false),'ACS-warehouse-L0.svg');
assert.equal(guestPlanFileName(guestVilla,1,true),'ACS-فيلا-تجريبية-مخطط-الدور-الأول.svg');
assert.equal(guestPlanFileName(guestVilla,2,true),'ACS-فيلا-تجريبية-مخطط-السطح.svg','the roof deck');
assert.equal(guestPlanFileName(guestVilla,1,false),'ACS-fila-tjribia-L1.svg');
for(const model of [warehouse,guestVilla])for(const arabic of [true,false])
  assert.doesNotMatch(guestPlanFileName(model,0,arabic),/apartment/i,'a '+model.meta.type+' plan never says «apartment»');
assert.equal(guestPlanFileName(warehouse,0),'ACS-warehouse-L0.svg','no browser known: the Latin name');
const guestPlan=fs.readFileSync('public/app/ui/guest-floor-plan.mjs','utf8');
assert.ok(guestPlan.includes('save(sheet(),guestPlanFileName(model,packet.level_index));'),'the visitor\'s plan download');
assert.ok(guestPlan.includes("guestPlanFileName(model,packet.level_index).replace(/svg$/,'png')"),'the same plan as a picture carries the same name');
assert.ok(!/download\s*=\s*[`'"]apartment/.test(guestPlan),'no «apartment-floor-N.svg» left');
const wiring=fs.readFileSync('public/app/ui/workspace-ui-wiring.js','utf8');
assert.ok(wiring.includes("import { buildingFileName, exportFileName } from './file-names.mjs';"),'the model tools name their files with the same helper');
assert.ok(fs.readFileSync('public/app/ui/shown-design.mjs','utf8').includes("exportName('notes')"),'the notes download, in the design\'s own notes');
for(const kind of ['view','model','building'])assert.ok(wiring.includes("exportName('"+kind+"')"),'the '+kind+' download');
assert.ok(!/exportBase\(|'ACS-(?:view|notes|model|building)'/.test(wiring),'no file named apart from the helper');
assert.ok(wiring.includes("return exportFileName({format,project:buildingFileName(lastBuilding&&lastBuilding.meta),what:{model:'model',building:'project',view:'snapshot',notes:'notes'}[kind]});"),'the visitor\'s files carry the building');
const studio=fs.readFileSync('public/app/ui/guest-software-studio.mjs','utf8');
assert.ok(studio.includes("link.download=exportFileName({format:'json',project:buildingFileName(model?.meta),what:'project'});"),'the visitor studio\'s project file');
assert.ok(!studio.includes("download='acs-guest-model.json'"),'no «acs-guest-model.json»');
for(const source of ['public/app/ui/approved-viewer.mjs','public/app/ui/connected-workspace.mjs'])
  assert.ok(!fs.readFileSync(source,'utf8').includes("fileName:'acs-لقطة.png'"),source+': no «acs-لقطة.png»');
const viewer=fs.readFileSync('public/app/ui/approved-viewer.mjs','utf8');
assert.equal(viewer.split("fileName:options.stillName||exportFileName({format:'png'})").length-1,2,'both viewers name their still with the helper');
console.log('PASS: the visitor\'s plan, still, model and project files are named by the building and floor («ACS-مستودع-مخطط-الدور-الأرضي.svg», «ACS-warehouse-L0.svg»), never «apartment»');

// ── round 5: «AI Construction Studio» where a visitor reads or hears it ─────
// The visitor studio's header and the workspace a screen reader announces said
// «AI Construction Studio»; they now say «ACS Cube · استوديو البناء» (the AI prompts and the
// IFC's own metadata keep the English name).
const BRAND='ACS Cube · استوديو البناء';
assert.ok(studio.includes('<b>'+BRAND+'</b>'),'the visitor studio\'s header');
assert.ok(!studio.includes('AI Construction Studio'),'no English name in the visitor studio');
const index=fs.readFileSync('public/index.html','utf8');
assert.ok(index.includes('<div id="acsWorkspace" role="application" lang="ar" dir="rtl" aria-label="'+BRAND+'">'),'the workspace, as a screen reader reads it (in Arabic)');
assert.ok(index.includes('<meta property="og:site_name" content="'+BRAND+'" />'),'the site name a shared link shows');
assert.ok(!index.includes('AI Construction Studio'),'no English name left on the page');
assert.ok(fs.readFileSync('tools/build_workspace_ui.py','utf8').includes('aria-label="'+BRAND+'">'),'the page\'s generator says it too');
assert.equal(JSON.parse(fs.readFileSync('acs_workspace.json','utf8')).ui_labels.studio.ar,BRAND,'and the workspace says it again once drawn in Arabic');
console.log('PASS: the visitor studio, the workspace\'s spoken name and the site name say «'+BRAND+'»');

// Review 2026-12-08 (FM-14): the product was named four ways («ACS», «ACS استوديو التصميم»,
// «ACS Cube · استوديو البناء», «AI Construction Studio»). One name wherever a product name is shown:
// every page's tab title, the sign-in card, the signed-in header. «مصمّم ACS الذكي» stays the
// name of the AI designer, a feature, not the product.
for(const page of ['public/index.html','public/privacy.html','public/terms.html','public/pricing.html','public/help.html','public/install/index.html','public/plan-review/index.html','public/admin/index.html','public/guest-plans/apartment-iphone.html','public/404.html']){
  const title=/<title>([^<]*)<\/title>/.exec(fs.readFileSync(page,'utf8'))?.[1]||'';
  assert.ok(title.endsWith(' · '+BRAND),page+': the tab title ends with the product\'s name, not «'+title+'»');
}
assert.ok(index.includes('<span><span lang="en" dir="ltr">ACS Cube</span> · استوديو البناء</span>'),'the sign-in card');
const signedIn=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
assert.ok(signedIn.includes('<span class="cw-brand" lang="en">ACS Cube</span><div class="cw-muted">استوديو البناء</div>'),'the signed-in header');
for(const [source,text] of [['public/app/ui/connected-workspace.mjs',signedIn],['public/index.html',index]])
  assert.ok(!text.includes('استوديو التصميم'),source+': no «استوديو التصميم»');
console.log('PASS: every page title, the sign-in card and the signed-in header say «'+BRAND+'»');

// Any name, where Arabic is kept: as written, safe on Windows, macOS, iOS and Android.
const BAD=BAD_MARKS;
for(const [name,fallback,want] of [
  ['مخطط الفيلا.pdf','ACS-plan-source','مخطط الفيلا.pdf'],                  // the owner's upload, as the owner named it
  ['مخطط 2.PDF','ACS-plan-source','مخطط 2.pdf'],
  ['plans.pdf',undefined,'plans.pdf'],
  ['a/b\\c:d*?"<>|.dxf',undefined,'a-b-c-d.dxf'],                              // what Windows refuses
  ['\u202Efdp.exe',undefined,'fdp.exe'],                                       // no direction override («exe.pdf» shown)
  ['تقرير\n\t.txt',undefined,'تقرير.txt'],                                    // no control characters
  ['  .مخطط.  .pdf',undefined,'مخطط.pdf'],                                     // no dot or space at either end
  ['...','ACS-plan-source','ACS-plan-source'],
  ['',undefined,'ACS-file'],
]){
  const got=savedFileName(name,fallback,true);
  assert.equal(got,want,JSON.stringify(name));
  assert.doesNotMatch(got,BAD,'safe: '+got);
}
const long=savedFileName('ملف '+'طويل '.repeat(60)+'.pdf','x',true);
assert.ok(Buffer.byteLength(long)<=200&&long.endsWith('طويل.pdf'),'a long name is cut between words, with its extension: '+long);
assert.equal(savedFileName('مخطط الفيلا.pdf','ACS-plan-source',false),'ACS-plan-source.pdf','where Arabic may be dropped: ASCII');
console.log('PASS: an Arabic name is saved as written, without what Windows refuses, hidden marks or control characters');

// ── every download of the connected workspace goes through these names ────
const workspace=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
assert.ok(/function download\(bytes,name,type\)\{[^\n]*a\.download=savedFileName\(name\);/.test(workspace),'the workspace\'s one download() names the file as the browser can keep it');
assert.ok(workspace.includes('const name=exportFileName({format,version:packet.revision.version,level:levelIndex,ext,roof,project:fileProject(),floor:Number.isInteger(levelIndex)?levelName(levelIndex,packet.projections):\'\'});'),'the approved exports');
assert.equal(exportFileName({format:'svg',version:3,level:1,ext:'.svg',project:'معرض',floor:'الميزانين',arabic:true}),'ACS-معرض-V3-مخطط-الميزانين.svg','a storey with a name of its own keeps it in its file');
assert.ok(workspace.includes("const roof=levelIndex!=='all'&&packet.projections.some(p=>p.level_index===levelIndex&&isRoofProjection(p));"),'a roof deck\'s sheet says so');
assert.ok(workspace.includes("name.slice(0,-ext.length)+'-'+fileWord('manifest')+'.json'"),'the receipt, beside its file');
assert.ok(workspace.includes("const stillName=exportFileName({format:'png',version:packet.revision.version,project:fileProject()});"),'the approved model\'s still');
assert.ok(workspace.includes("const stillName=designerFileName({name:fileWord('snapshot')+'.png',version:origin?.version??null,project:fileProject()});"),'the designer model\'s still');
assert.ok(workspace.includes("function fileProject(){const o=$('cwProject')?.selectedOptions?.[0];return projectName(o?.dataset?.name??o?.textContent??'',projectId);}"),'the open project, by its own name');
assert.ok(!/projectSlug|asciiFileName/.test(workspace),'no Latin spelling forced on the workspace\'s names');
assert.ok(workspace.includes('const name=designerFileName({name:d.name,version:origin?.version??null,project:fileProject()});download(bytes64(d.data_base64),name,type);'),'the designer\'s files');
assert.ok(!/'(?:مخطط|نموذج|ملف-مراجعة|تقرير-التصميم)[^']*'\s*[,+]/.test(workspace.slice(workspace.indexOf('async function exportFile('),workspace.indexOf('function showViewerFallback('))),'no fixed Arabic file name left in the export path');
assert.ok(workspace.includes("designerFileName({name:'report.txt',version,project:fileProject()})"),'the designer report');
assert.ok(!workspace.includes("'ACS-design-report.txt'"),'no report name without its project');
const upload=fs.readFileSync('public/app/ui/plan-upload.mjs','utf8');
assert.ok(upload.includes("a.download=savedFileName(data.name,'ACS-plan-source');"),'the owner\'s uploaded plan, by the name the owner gave it');
const photoreal=fs.readFileSync('public/app/ui/photoreal.mjs','utf8');
assert.ok(photoreal.includes("a.download=asciiFileName(name,'ACS-AI-render');"),'the images and the album (ASCII names: no Arabic in them)');
assert.ok(!/a\.download\s*=\s*(?!asciiFileName\(|savedFileName\()/.test(workspace+upload+photoreal),'no other download name in these modules');
console.log('PASS: the workspace, the plan upload and the photoreal downloads all save under these names');
