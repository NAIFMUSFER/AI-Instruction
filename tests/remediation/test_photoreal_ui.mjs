import assert from 'node:assert/strict';
import fs from 'node:fs';
import {CAPTION,LIGHTING,LONG_SIDE,MAX_BYTES,bytesToBase64,leftToday,ownerError,showAlbum,showRender,stillSize} from '../../public/app/ui/photoreal.mjs';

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

// The renders left today say the server's own number (per_day), never a fixed five;
// with no count from the server (exempt, or a limit of 100 a day or more) nothing is said.
// Audit AR-07/VB-12: in the page's Western digits, as the rest of the workspace.
assert.equal(leftToday(5,5),' متبقٍّ لك اليوم: 5 من 5.');
assert.equal(leftToday(7,10),' متبقٍّ لك اليوم: 7 من 10.');
assert.equal(leftToday(0,5),' استخدمت صور اليوم كلها (5)؛ تتاح صورة جديدة بعد 24 ساعة من أقدمها.');
assert.equal(leftToday(0,1),' استخدمت صورتك اليوم؛ تتاح صورة جديدة بعد 24 ساعة منها.');
assert.equal(leftToday(0,2),' استخدمت صورتيك اليوم؛ تتاح صورة جديدة بعد 24 ساعة من أقدمهما.');
for(const [remaining,perDay] of [[null,1000],[null,5],[undefined,null],[-1,5]])assert.equal(leftToday(remaining,perDay),'',remaining+' of '+perDay);
assert.ok(!source.includes('من ٥')&&!source.includes('من 5')&&!source.includes('الخمس'),'no fixed five left in the page');
assert.ok(!/[٠-٩]/.test(source.replace(/\/\/.*$/gm,'')),'no Arabic-Indic digit left in what the page says');
assert.ok(source.includes("const left=unlimited?'':leftToday(remaining,perDay);")&&source.includes('perDay=count(data.per_day);albumsPerDay=count(data.albums_per_day);'),
  'the note reads the number the list sends');
assert.ok(!source.includes('من ٢')&&source.includes("(albumsPerDay?' من '+String(albumsPerDay):'')"),
  'the album dialog says its own number too');
assert.ok(!/videos?Per|videos?Left|videos_(?:per_day|remaining)/.test(source),'no video tour count: the tour is not offered (owner 2026-12-01)');
console.log('PASS: the renders left today use the server\'s per_day, and nothing is said with no practical limit');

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
// A still needs the same lighting as the walk camera, even when the album
// moved indoors without drawing an interactive frame first.
for (const light of ['light()', 'syncCeilings()']) {
  const still = 'try{renderer.setPixelRatio(ratio);'+light+';renderer.render(scene,camera);return read(canvas);}'
    +'finally{renderer.setPixelRatio(before);render();}';
  assert.equal(viewer.split(still).length - 1, 1, light+': one lit frame from the same camera, then restore the view');
}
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
const exporter=workspace.slice(workspace.indexOf('async function exportFile('),workspace.indexOf('function showViewerFallback('));
assert.ok(!/photoreal\(|attachPhotoreal|render_id/.test(exporter.replace("photoreal(host,'approved',revisionId);",'')),'the export path only mounts the button on the 3D view');
const main=fs.readFileSync('public/app/main.js','utf8');
assert.ok(main.indexOf("import './ui/photoreal.mjs';")>0&&main.indexOf("import './ui/photoreal.mjs';")<main.indexOf("import './ui/connected-workspace.mjs';"));
console.log('PASS: the button on the approved and the designer model, «صور تخيلية» apart from the engineering files');

// fal.ai is named where the page says what is sent to whom.
const privacy=fs.readFileSync('public/privacy.html','utf8');
assert.ok(privacy.includes('<strong>fal.ai</strong>، وهي خدمة خارجية')&&privacy.includes('an external image-processing service'));
console.log('PASS: the privacy page names fal.ai and what is sent to it');

// Review 36: when the band could not be drawn, the three downloads saved the bare picture,
// which then travelled without «صورة تخيلية للعرض». Now nothing is saved, the dialog says
// so in Arabic, and the button stays for another try. A minimal DOM, no browser.
{
  class FakeNode{
    constructor(tag){Object.assign(this,{tagName:tag.toUpperCase(),children:[],listeners:{},attrs:{},textContent:'',disabled:false,hidden:false,className:'',dataset:{}});}
    append(...nodes){for(const n of nodes){n.parent=this;this.children.push(n);}}
    before(node){node.parent=this.parent;this.parent.children.splice(this.parent.children.indexOf(this),0,node);}
    closest(tag){return this.tagName===tag.toUpperCase()?this:this.parent?.closest(tag);}
    querySelector(tag){return this.children.find(c=>c.tagName===tag.toUpperCase());}
    remove(){} replaceWith(){} focus(){} scrollIntoView(){} showModal(){this.open=true;}
    close(){for(const f of this.listeners.close||[])f();}
    setAttribute(k,v){this.attrs[k]=String(v);}
    addEventListener(t,f){(this.listeners[t]??=[]).push(f);}
    getBoundingClientRect(){return {left:0,right:0};}
    click(){if(this.tagName==='A')downloads.push({name:this.download,blob:objects.get(this.href)});}
    async press(){for(const f of this.listeners.click||[])await f();}
    find(cls){for(const c of this.children){if(c.className.split(' ').includes(cls))return c;const deep=c.find(cls);if(deep)return deep;}return null;}
    getContext(){return new Proxy({},{get:(t,k)=>k in t?t[k]:()=>{},set:(t,k,v)=>{t[k]=v;return true;}});}
    toBlob(done){done(new Blob(['CAPTIONED']));}
  }
  const downloads=[],objects=new Map();
  let refuse=new Set();
  globalThis.document={createElement:tag=>new FakeNode(tag),getElementById:()=>null,body:new FakeNode('body')};
  URL.createObjectURL=blob=>{const url='blob:'+objects.size;objects.set(url,blob);return url;};
  URL.revokeObjectURL=()=>{};
  globalThis.createImageBitmap=async blob=>{if(refuse.has(await blob.text()))throw new Error('decode');return {width:40,height:30,close(){}};};
  const captures=[];
  globalThis.Image=class{async decode(){assert.ok(objects.has(this.src));}};
  const request=async ask=>{
    if(ask.capture)captures.push(ask.render_id);
    return {media_type:'image/png',data_base64:Buffer.from((ask.capture?'FRAME-':'RAW-')+ask.render_id).toString('base64')};
  };
  const saved=async()=>Promise.all(downloads.map(d=>d.blob.text()));

  refuse=new Set(['RAW-one']);
  const single=await showRender(request,{id:'one',lighting:'day',created_at:'2026-12-01T10:00:00Z'},{project:'abc'});
  const save=single.find('cw-primary'),line=single.find('pr-save-error'),compare=single.find('pr-compare');
  assert.deepEqual(captures,[],'the original is loaded only on demand');
  await compare.press();
  assert.equal(save.hidden,true);
  assert.match(single.find('pr-caption').textContent,/اللقطة الأصلية/);
  await compare.press();
  assert.equal(save.hidden,false);
  assert.equal(single.find('pr-caption').textContent,CAPTION);
  assert.deepEqual(captures,['one']);
  await save.press();
  assert.deepEqual(downloads,[],'a picture without its band is not saved');
  assert.equal(line.hidden,false);
  assert.match(line.textContent,/تعذّر وضع عبارة «صورة تخيلية للعرض» على الصورة، فلم تُنزَّل/);
  assert.equal(line.attrs.role,'alert');
  assert.equal(save.disabled,false,'the button stays for another try');
  refuse=new Set();
  await save.press();
  assert.deepEqual(await saved(),['CAPTIONED'],'the next try saves the picture with its band');
  assert.equal(line.hidden,true,'and the line goes');

  downloads.length=0;
  refuse=new Set(['RAW-b']);
  const items=[{id:'a',state:'SUCCEEDED',kind:'album_item',album_index:0,view_name:'front',lighting:'day'},
    {id:'b',state:'SUCCEEDED',kind:'album_item',album_index:1,view_name:'rear',lighting:'day'}];
  const album=await showAlbum(request,{items},{project:'abc'});
  const albumLine=album.find('pr-save-error'),slides=album.find('pr-strip').children;
  await slides[1].find('pr-compare').press();
  assert.equal(slides[0].find('pr-save').hidden,false);
  assert.equal(slides[1].find('pr-save').hidden,true);
  await slides[1].find('pr-compare').press();
  assert.deepEqual(captures,['one','b']);
  assert.equal(slides[1].find('pr-save').hidden,false);
  await slides[1].find('pr-save').press();
  assert.deepEqual(downloads,[],'an album picture without its band is not saved');
  assert.match(albumLine.textContent,/فلم تُنزَّل/);
  await album.find('pr-save-all').press();
  assert.deepEqual(await saved(),['CAPTIONED'],'«تنزيل الكل» saves only the pictures with their band');
  assert.equal(albumLine.textContent,'لم تُنزَّل 1 من الصور: تعذّر وضع عبارة «صورة تخيلية للعرض» عليها. حاول مرة أخرى.');
  assert.equal(album.find('pr-save-all').disabled,false);
  refuse=new Set();downloads.length=0;
  await album.find('pr-save-all').press();
  assert.equal((await saved()).join(),'CAPTIONED,CAPTIONED');
  assert.equal(albumLine.hidden,true);
  console.log('PASS: a picture is never downloaded without «صورة تخيلية للعرض»; a failed band is said in Arabic and can be tried again');
}
