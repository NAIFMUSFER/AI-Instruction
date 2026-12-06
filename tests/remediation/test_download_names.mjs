import assert from 'node:assert/strict';
import fs from 'node:fs';
import {asciiFileName,designerFileName,exportFileName,projectSlug} from '../../public/app/ui/file-names.mjs';

// Live 2026-11-30 (builds 2e48218 and f89d903): every approved export, the review
// file, each album image and the video were saved as «download», with no
// extension, while the status line showed the Arabic name: Chromium on a system
// whose locale is not UTF-8 drops a blob link's Arabic `download` name (verified
// with LANG unset, headless and new headless; an ASCII name survives). Every file
// the connected workspace saves is named in ASCII and keeps its extension. The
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
console.log('PASS: every saved file carries the project in Latin letters, and the designer\'s files say «designer»');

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

// ── every download of the connected workspace goes through these names ────
const workspace=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
assert.ok(/function download\(bytes,name,type\)\{[^\n]*a\.download=asciiFileName\(name\);/.test(workspace),'the workspace\'s one download() names in ASCII');
assert.ok(workspace.includes('const name=exportFileName({format,version:packet.revision.version,level:levelIndex,ext,project:fileProject()});'),'the approved exports');
assert.ok(workspace.includes("function fileProject(){const o=$('cwProject')?.selectedOptions?.[0];return projectSlug(o?.dataset?.name??o?.textContent??'',projectId);}"),'the open project, by its own name');
assert.ok(workspace.includes('const name=designerFileName({name:d.name,version:origin?.version??null,project:fileProject()});download(bytes64(d.data_base64),name,type);'),'the designer\'s files');
assert.ok(!/'(?:مخطط|نموذج|ملف-مراجعة|تقرير-التصميم)[^']*'\s*[,+]/.test(workspace.slice(workspace.indexOf('async function exportFile('),workspace.indexOf('function showViewerFallback('))),'no Arabic file name left in the export path');
assert.ok(workspace.includes("designerFileName({name:'report.txt',version,project:fileProject()})"),'the designer report');
assert.ok(!workspace.includes("'ACS-design-report.txt'"),'no report name without its project');
const upload=fs.readFileSync('public/app/ui/plan-upload.mjs','utf8');
assert.ok(upload.includes("a.download=asciiFileName(data.name,'ACS-plan-source');"),'the owner\'s uploaded plan');
const photoreal=fs.readFileSync('public/app/ui/photoreal.mjs','utf8');
assert.ok(photoreal.includes("a.download=asciiFileName(name,'ACS-AI-render');"),'the images and the album');
assert.ok(!/a\.download\s*=\s*(?!asciiFileName\()/.test(workspace+upload+photoreal),'no other download name in these modules');
console.log('PASS: the workspace, the plan upload and the photoreal downloads all save under ASCII names');
