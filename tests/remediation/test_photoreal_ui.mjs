import assert from 'node:assert/strict';
import fs from 'node:fs';
import {CAPTION,LIGHTING,LONG_SIDE,MAX_BYTES,bytesToBase64,ownerError,stillSize} from '../../public/app/ui/photoreal.mjs';

// «صورة واقعية بالذكاء الاصطناعي» (owner 2026-11-30): the 3D view as the owner
// placed it becomes a photoreal image through fal.ai (acs_photoreal.py). This file
// holds the page's own rules; test_photoreal_browser.cjs drives it in Chromium.

assert.equal(CAPTION,'صورة تخيلية للعرض — المرجع هو المخططات والمجسّم');
assert.deepEqual(LIGHTING,[['day','نهار'],['sunset','غروب'],['night','ليل']]);
const source=fs.readFileSync('public/app/ui/photoreal.mjs','utf8');
assert.ok(/let lighting='day';/.test(source),'نهار is the default time of day');
console.log('PASS: the caption and the times of day نهار / غروب / ليل (نهار first and chosen)');

// The still keeps the canvas's shape with its long side at 1536 px, from any screen.
assert.equal(LONG_SIDE,1536);assert.equal(MAX_BYTES,4*1024*1024);
for(const [w,h] of [[393,400],[393,852],[1200,640],[1920,1080],[640,640],[3000,1000],[100,50]]){
  const size=stillSize(w,h);
  assert.equal(Math.max(size.width,size.height),1536,'long side 1536 for '+w+'x'+h+': '+JSON.stringify(size));
  assert.ok(size.width<=1536&&size.height<=1536);
  assert.ok(Math.abs(size.width/size.height-w/h)<0.01,'the framing is kept for '+w+'x'+h);
  assert.ok(Math.abs(size.ratio*Math.max(w,h)-1536)<1e-9,'drawn at the pixel ratio that gives 1536');
}
assert.deepEqual(stillSize(393,400,1024),{ratio:1024/400,width:1006,height:1024},'a smaller retry for a busy scene');
console.log('PASS: the capture is the view as framed, its long side capped at 1536 px (a phone at 393 px included)');

// Only Arabic reaches the owner; a technical or English text becomes a plain message.
assert.equal(ownerError({message:'لكل حساب ٥ صور واقعية يوميًا.'}),'لكل حساب ٥ صور واقعية يوميًا.');
for(const message of ['Traceback (most recent call last)','PHOTOREAL_PROVIDER_KEY','fetch failed',undefined,'ب'.repeat(401)])
  assert.ok(/^تعذّر إعداد الصورة الواقعية/.test(ownerError({message})),String(message).slice(0,40));
console.log('PASS: errors are the server\'s Arabic message or a plain Arabic one, never a stack or a code');

const bytes=new Uint8Array(70000);for(let i=0;i<bytes.length;i++)bytes[i]=(i*31)&255;
assert.equal(bytesToBase64(bytes),Buffer.from(bytes).toString('base64'));
console.log('PASS: the capture is sent as base64, large images included');

// The page sends what the server checks, and nothing more.
assert.ok(/action:'start',render_id:id,lighting,view_source:source,revision_id:revisionId\|\|null,capture_base64:capture/.test(source));
assert.ok(source.includes("'/v1/projects/'+id+'/workspace/photoreal'"),'its own route, with the signed-in session');
for(const blocked of [/\.style\s*\.\s*cssText\s*=/,/setAttribute\(\s*['"]style['"]/,/style\s*=\s*"/,/innerHTML/])
  assert.ok(!blocked.test(source),'no inline style or HTML under the page CSP: '+blocked);
assert.ok(source.includes("el('figcaption',CAPTION,figure,'pr-caption')"),'the caption is part of the figure, with no way to close it');
assert.ok(/ctx\.fillText\(CAPTION/.test(source),'the downloaded image carries the caption too');
assert.ok(source.includes("say('الخدمة غير مفعّلة بعد.')"),'without FAL_KEY the button says the service is not on yet');
console.log('PASS: the request, the route, the CSP-safe DOM, the permanent caption and the not-yet-enabled state');

// The viewers expose one still hook and drop it when disposed; nothing else changes.
const viewer=fs.readFileSync('public/app/ui/approved-viewer.mjs','utf8');
assert.equal((viewer.match(/container\.acsStill=\(ratio,read\)=>/g)||[]).length,2,'both viewers: the approved model and the designer model');
assert.equal((viewer.match(/delete container\.acsStill/g)||[]).length,2,'both drop it on dispose');
assert.ok(/renderer\.setPixelRatio\(ratio\);renderer\.render\(scene,camera\);return read\(canvas\);\}finally\{renderer\.setPixelRatio\(before\);render\(\);\}/.test(viewer),
  'one frame from the same camera, then the view as it was');
console.log('PASS: both 3D viewers draw one still from the owner\'s camera and restore their view');

// The workspace mounts the button on both viewers and lists the renders apart.
const workspace=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
assert.ok(workspace.includes("import {attachPhotoreal,createRenderGallery} from './photoreal.mjs';"));
assert.ok(workspace.includes("photoreal(host,'designer',revisionId);"),'the designer model gets the button');
assert.ok(workspace.includes("photoreal(host,'approved',revisionId);"),'the approved model gets the button');
assert.ok(workspace.includes("renders=createRenderGallery(root.querySelector('[data-step-panel=\"4\"]')"),'«صور تخيلية» on the 3D step');
assert.ok(workspace.includes("if(n!==4)clearViewer();else renders?.refresh();"),'listed when the 3D step opens');
assert.ok(/<section id="cwRenders" class="cw-renders"|'cw-renders'/.test(source)&&source.includes("el('h3','صور تخيلية',section)"));
// Never an engineering deliverable: the download buttons and the export path do not know it.
const downloads=workspace.slice(workspace.indexOf('<h3 class="cw-downloads-title">'),workspace.indexOf('</details></section>',workspace.indexOf('<h3 class="cw-downloads-title">')));
assert.ok(downloads.length>100&&!/photoreal|تخيلية/.test(downloads),'not among the engineering files');
const exporter=workspace.slice(workspace.indexOf('async function exportFile('),workspace.indexOf('async function verifyArtifactDelivery('));
assert.ok(!/photoreal\(|attachPhotoreal|render_id/.test(exporter.replace("photoreal(host,'approved',revisionId);",'')),'the export path only mounts the button on the 3D view');
const main=fs.readFileSync('public/app/main.js','utf8');
assert.ok(main.indexOf("import './ui/photoreal.mjs';")>0&&main.indexOf("import './ui/photoreal.mjs';")<main.indexOf("import './ui/connected-workspace.mjs';"));
console.log('PASS: the button on the approved and the designer model, «صور تخيلية» apart from the engineering files');

// fal.ai is named where the page says what is sent to whom.
const privacy=fs.readFileSync('public/privacy.html','utf8');
assert.ok(privacy.includes('<strong>fal.ai</strong>، وهي خدمة خارجية')&&privacy.includes('an external image-processing service'));
console.log('PASS: the privacy page names fal.ai and what is sent to it');
