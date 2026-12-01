import assert from 'node:assert/strict';
import fs from 'node:fs';
import {asciiFileName,exportFileName} from '../../public/app/ui/file-names.mjs';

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
assert.ok(workspace.includes('const name=exportFileName({format,version:packet.revision.version,level:levelIndex,ext});'),'the approved exports');
assert.ok(!/'(?:مخطط|نموذج|ملف-مراجعة|تقرير-التصميم)[^']*'\s*[,+]/.test(workspace.slice(workspace.indexOf('async function exportFile('),workspace.indexOf('function showViewerFallback('))),'no Arabic file name left in the export path');
assert.ok(workspace.includes("'ACS-design-report.txt'"),'the designer report');
const upload=fs.readFileSync('public/app/ui/plan-upload.mjs','utf8');
assert.ok(upload.includes("a.download=asciiFileName(data.name,'ACS-plan-source');"),'the owner\'s uploaded plan');
const photoreal=fs.readFileSync('public/app/ui/photoreal.mjs','utf8');
assert.ok(photoreal.includes("a.download=asciiFileName(name,'ACS-AI-render');"),'the images and the album');
assert.ok(!/a\.download\s*=\s*(?!asciiFileName\()/.test(workspace+upload+photoreal),'no other download name in these modules');
console.log('PASS: the workspace, the plan upload and the photoreal downloads all save under ASCII names');
