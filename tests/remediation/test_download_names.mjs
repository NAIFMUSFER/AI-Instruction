import assert from 'node:assert/strict';
import fs from 'node:fs';
import {asciiFileName,designerFileName,exportFileName,keepsArabicNames,projectName,projectSlug,savedFileName} from '../../public/app/ui/file-names.mjs';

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

// ── the approved exports: «ACS-V1-plan-all-floors.pdf» and the rest ─────────
const exported=[['pdf',0,'.pdf'],['svg',0,'.svg'],['svg','all','.svg'],['dxf',0,'.dxf'],['dxf','all','.dxf'],['ifc',0,'.ifc'],['gltf',0,'.gltf'],['review',0,'.json']]
  .map(([format,level,ext])=>exportFileName({format,version:1,level,ext}));
assert.deepEqual(exported,['ACS-V1-plan-all-floors.pdf','ACS-V1-L0.svg','ACS-V1-all-floors.svg','ACS-V1-L0.dxf','ACS-V1-all-floors.dxf','ACS-V1.ifc','ACS-V1-model.gltf','ACS-V1-review.json']);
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
assert.equal(exportFileName({format:'pdf',version:1,level:'all',ext:'.pdf',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V1-plan-all-floors.pdf');
assert.equal(exportFileName({format:'svg',version:1,level:0,ext:'.svg',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V1-L0.svg');
assert.equal(exportFileName({format:'dxf',version:2,level:'all',ext:'.dxf',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V2-all-floors.dxf');
assert.equal(exportFileName({format:'ifc',version:2,level:0,ext:'.ifc',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V2.ifc');
assert.equal(exportFileName({format:'review',version:2,level:0,ext:'.json',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V2-review.json');
assert.equal(designerFileName({name:'plans.pdf',version:1,project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V1-designer-plans.pdf');
assert.equal(designerFileName({name:'report.txt',version:1,project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-V1-designer-report.txt');
assert.equal(designerFileName({name:'مخطط.pdf',project:arabicVilla,arabic:true}),'ACS-فيلا-العدة-3-designer-مخطط.pdf','an Arabic file name, kept');
assert.notEqual(exportFileName({format:'pdf',version:1,ext:'.pdf',project:projectName('إطلاق2-مستودع','',true),arabic:true}),
  exportFileName({format:'pdf',version:1,ext:'.pdf',project:arabicVilla,arabic:true}),'two projects never share a name');
console.log('PASS: where the browser keeps Arabic, a saved file carries the project\'s own Arabic name («ACS-فيلا-العدة-3-V1-plan-all-floors.pdf»)');

// Any name, where Arabic is kept: as written, safe on Windows, macOS, iOS and Android.
const BAD=/[\\/:*?"<>|\u0000-\u001F\u007F-\u009F\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]/;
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
assert.ok(workspace.includes('const name=exportFileName({format,version:packet.revision.version,level:levelIndex,ext,project:fileProject()});'),'the approved exports');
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
