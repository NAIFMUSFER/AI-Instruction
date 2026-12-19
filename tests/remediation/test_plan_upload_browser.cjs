'use strict';
// The owner's "upload my own plan" path in the shipped page, on a phone and on
// a desktop: a 12 MP phone photo, a file that is not a plan, a two-page PDF
// mapped to two floors, the scale and north questions, the paid
// confirmation, the read's review beside its original, and delete.
// Actual workspace routes with the CI-only identity and controlled provider of
// connected_workspace_browser_server.py; no live account or provider.
//   PYTHON=<venv python> node tests/remediation/test_plan_upload_browser.cjs
// ACS_UPLOAD_UI_PORT picks the loopback port; ACS_UPLOAD_UI_SHOTS, a folder
// for phone screenshots (deviceScaleFactor 1).
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn,execFileSync}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
// What the page says when an uploaded plan has no type chosen yet (FB-01 re-review).
const UPLOAD_TYPE=JSON.parse(fs.readFileSync(path.join(ROOT,'acs_programs.json'),'utf8')).trial_closed.upload_type_ar;
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
// Sign-in works only on the official site's origin (any other is a preview copy).
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB,'app','boot','api-base.js'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
const PY=process.env.PYTHON||'python',PORT=Number(process.env.ACS_UPLOAD_UI_PORT||8893),SHOTS=process.env.ACS_UPLOAD_UI_SHOTS||'';
const delay=ms=>new Promise(r=>setTimeout(r,ms));
let checks=0;const ok=(value,label)=>{assert.ok(value,label);checks++;};

function inputs(dir){
  execFileSync(PY,['-c',`import sys, io
from PIL import Image, ImageDraw
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject
d=sys.argv[1]
# A 12 MP phone photo of a plan, with camera and GPS metadata.
im=Image.new('RGB',(3024,4032),(236,232,222)); g=ImageDraw.Draw(im)
for i in range(0,3024,180): g.line([(i,0),(i+40,4032)],fill=(40,40,52),width=6)
for j in range(0,4032,220): g.line([(0,j),(3024,j+30)],fill=(40,40,52),width=6)
ex=Image.Exif(); ex[0x010F]='ExamplePhone'; ex[0x8825]={1:'N',2:(24.0,42.0,0.0)}
im.save(d+'/phone_12mp.jpg','JPEG',quality=85,exif=ex)
# Review 2026-11-30 (#23): a small phone photo (under 2576 px and 5 MB), turned
# by its EXIF orientation (6: shown upright 600x800), with camera and GPS data.
im=Image.new('RGB',(800,600),(236,232,222)); g=ImageDraw.Draw(im)
for i in range(0,800,60): g.line([(i,0),(i,600)],fill=(40,40,52),width=4)
for j in range(0,600,60): g.line([(0,j),(800,j)],fill=(40,40,52),width=4)
g.rectangle([0,0,200,100],fill=(200,30,30))
ex=Image.Exif(); ex[0x010F]='ExamplePhone'; ex[0x0112]=6; ex[0x8825]={1:'N',2:(24.0,42.0,0.0),3:'E',4:(46.0,40.0,0.0)}
im.save(d+'/small_gps.jpg','JPEG',quality=90,exif=ex)
# The same drawing as a clean JPEG and PNG (kept byte for byte), and a PNG with a text chunk.
im.save(d+'/clean.jpg','JPEG',quality=90); im.save(d+'/clean.png')
from PIL import PngImagePlugin
info=PngImagePlugin.PngInfo(); info.add_text('Author','Owner Name'); im.save(d+'/texted.png',pnginfo=info)
# Not a plan: a colourful photo-like picture.
im=Image.new('RGB',(1200,900)); px=im.load()
import math
for y in range(900):
  for x in range(1200): px[x,y]=(int(128+120*math.sin(x/37+y/53)),int(128+120*math.sin(x/23-y/41)),int(128+120*math.cos((x+y)/61)))
im.save(d+'/not_a_plan.jpg','JPEG',quality=85)
# A two-page vector PDF, one floor drawn per page.
w=PdfWriter()
for x in (20,100):
  p=w.add_blank_page(width=300,height=300); s=DecodedStreamObject()
  s.set_data(('0 0 0 RG 2 w %s 20 80 100 re S 20 20 260 260 re S 20 150 m 280 150 l S' % x).encode())
  p[NameObject('/Contents')]=w._add_object(s)
w.write(d+'/two_floors.pdf')
# AutoCAD files (owner 2026-11-30): two floors side by side in millimetres; one
# floor with no unit stated (centimetres by its size); a DWG; a broken .dxf.
import ezdxf
def villa(path, units, k, names):
  doc=ezdxf.new('R2018',setup=True,units=units); msp=doc.modelspace()
  for f,name in enumerate(names):
    ox=f*40*k
    msp.add_lwpolyline([(ox,0),(ox+25*k,0),(ox+25*k,36*k),(ox,36*k)],close=True)
    msp.add_line((ox+10*k,0),(ox+10*k,36*k)); msp.add_line((ox,20*k),(ox+25*k,20*k))
    msp.add_text(name,height=0.5*k).set_placement((ox+2*k,30*k))
  doc.saveas(path)
villa(d+'/two_floors.dxf',4,1000.0,['مجلس الرجال','غرفة النوم الرئيسية'])
villa(d+'/no_units.dxf',0,100.0,['صالة'])
open(d+'/plan.dwg','wb').write(b'AC1032'+bytes(200))
open(d+'/broken.dxf','wb').write(bytes(range(256))*20)`,dir]);
}
async function planReads(){return (await (await fetch('http://127.0.0.1:'+PORT+'/test-plan-reads')).json());}

async function stats(){return (await (await fetch('http://127.0.0.1:'+PORT+'/test-stats')).json());}
async function objects(){return (await (await fetch('http://127.0.0.1:'+PORT+'/test-source-objects')).json());}
async function shot(page,name){if(!SHOTS)return;fs.mkdirSync(SHOTS,{recursive:true});await page.screenshot({path:path.join(SHOTS,name+'.png'),fullPage:false});}
async function status(page,text){await page.waitForFunction(t=>document.querySelector('#cwSourceStatus')?.textContent.includes(t)||document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout:20000});}

// A signed-in page on a new project, every request to the backend recorded.
async function signIn(browser,width,project){
  const phone=width<600;
  const context=await browser.newContext({viewport:{width,height:phone?852:900},deviceScaleFactor:1,acceptDownloads:true});
  const page=await context.newPage(),errors=[],bodies=[],sources=[];
  const snap=name=>shot(page,(phone?'phone-':'desktop-')+name);
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',async route=>{
    const req=route.request(),url=new URL(req.url());
    if(url.hostname==='acs-engine.onrender.com'){
      if(req.method()==='POST'&&url.pathname.endsWith('/workspace'))bodies.push(req.postDataJSON());
      if(req.method()==='POST'&&url.pathname.endsWith('/plan-source')){const b=req.postDataJSON();if(b.action!=='list')sources.push({action:b.action,media_type:b.media_type,page:b.page,data:b.data_base64});}
      return route.fulfill({response:await route.fetch({url:'http://127.0.0.1:'+PORT+url.pathname+url.search})});
    }
    if(url.origin!==ORIGIN)return route.abort();
    const f=path.resolve(PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
    if(!f.startsWith(PUB+path.sep)||!fs.existsSync(f)||!fs.statSync(f).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({status:200,headers:{'content-type':MIME[path.extname(f)]||'application/octet-stream','content-security-policy':CSP},body:fs.readFileSync(f)});
  });
  await page.goto(ORIGIN+'/?signin=1');
  await page.locator('#acsAuthEmailToggle').click();await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await page.locator('#lgGo').click();
  await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('مشروعك جاهز'));
  await page.locator('#cwNewProject').click();await page.locator('#cwProjectName').fill(project);
  await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),page.locator('#cwNewProjectForm button[type=submit]').click()]);
  await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('مشروعك جاهز'));
  return {context,page,errors,bodies,sources,snap};
}

// Owner 2026-11-30: the plan as an AutoCAD file. A DWG is answered at once with
// AutoCAD's own export steps; a broken .dxf is refused with the server's reason;
// a DXF with two floors side by side is drawn by the server (free), its unit read
// from the file, one part saved per floor, and each floor read at the file's scale
// with its own room names. A file with no unit says the unit it assumed.
async function runDxf(browser,dir,width){
  const {context,page,errors,bodies,sources,snap}=await signIn(browser,width,'مخطط أوتوكاد '+width);
  await page.locator('#cwType').selectOption('residential');
  await page.locator('#cwTypeChips [data-type="villa"]').click();   // an upload names its type first (FB-01)
  await page.locator('#cwBrief').fill('فيلا سكنية من دورين كما في ملف أوتوكاد.');
  await page.locator('#cwLevels').fill('2');
  await page.locator('#cwStartMode').selectOption('upload');
  ok((await page.locator('#cwPlanFile').getAttribute('accept')).split(',').includes('.dxf'),'DXF: the file picker offers .dxf');
  ok((await page.locator('#cwUploadPanel').textContent()).includes('ملف أوتوكاد DXF'),'DXF: the panel names AutoCAD DXF');
  const generationBefore=(await stats()).generation,before=await objects();
  const count=(list,part)=>list.filter(o=>o.key.endsWith('/'+part)).length;

  await page.locator('#cwPlanFile').setInputFiles(path.join(dir,'plan.dwg'));
  await status(page,'ملفات DWG لا نفتحها مباشرة');
  const dwg=await page.locator('#cwSourceStatus').textContent();
  ok(dwg.includes('«Save As»')&&dwg.includes('AutoCAD 2018 DXF (*.dxf)')&&dwg.includes('DWG To PDF.pc3'),'DWG: AutoCAD\'s own menu words: '+dwg);
  ok(await page.locator('#cwSaveSource').isDisabled()&&sources.length===0,'DWG: nothing to save and nothing sent');

  await page.locator('#cwPlanFile').setInputFiles(path.join(dir,'broken.dxf'));
  await status(page,'لا يبدو ملف DXF');
  ok((await page.locator('#cwSourceStatus').textContent()).startsWith('لا يمكن استخدام هذا الملف كما هو: الملف لا يبدو ملف DXF'),'DXF: a broken file is refused in plain Arabic');
  ok(await page.locator('#cwSaveSource').isDisabled(),'DXF: a refused file cannot be saved');

  await page.locator('#cwPlanFile').setInputFiles(path.join(dir,'two_floors.dxf'));
  await status(page,'رسمنا الرسم كاملًا من ملفك');
  ok((await page.locator('#cwSourceStatus').textContent()).includes('جزءان منفصلان'),'DXF: the two floors are found');
  ok(await page.locator('#cwPdfPagePanel').isVisible()&&(await page.locator('#cwPdfPageLabel').textContent())==='الجزء المطلوب من الرسم','DXF: the parts are picked like PDF pages');
  const parts=await page.locator('#cwPdfPage option').allTextContents();
  ok(parts.length===3&&parts[0].startsWith('الرسم كاملًا')&&parts[1].startsWith('الجزء 1 من 2')&&parts[2].startsWith('الجزء 2 من 2'),'DXF: whole drawing and two floors: '+JSON.stringify(parts));
  ok(parts[1].includes('25.0 × 36.0 م'),'DXF: each part is sized from the file: '+parts[1]);
  ok((await page.locator('#cwDxfUnits').textContent()).includes('وحدة الرسم مذكورة في الملف: المليمتر'),'DXF: the unit comes from the file');
  ok(await page.locator('#cwDxfUnitPick').isHidden(),'DXF: no unit question when the file states it');
  ok(await page.locator('#cwSourceScale').inputValue()==='file','DXF: the scale is taken from the file');
  ok(await page.locator('#cwNotPlan').isHidden(),'DXF: no «not a plan» warning on a CAD drawing');
  const side=await page.locator('#cwSourcePreview').evaluate(img=>new Promise(r=>{const i=new Image();i.onload=()=>r(Math.max(i.naturalWidth,i.naturalHeight));i.src=img.src;}));
  ok(side===2576,'DXF: the server draws it at the read size, got '+side);
  await page.locator('#cwPdfPage').selectOption('2');await status(page,'رسمنا الجزء 1 من 2 من ملفك');
  await page.locator('#cwSourcePreview').scrollIntoViewIfNeeded();await snap('07-dxf-part');
  ok((await stats()).generation===generationBefore&&(await objects()).length===before.length,'DXF: drawing the parts stores nothing and pays nothing');
  ok(sources.every(s=>s.action==='inspect'&&s.media_type==='image/vnd.dxf'),'DXF: only the free inspection ran: '+JSON.stringify(sources));

  await page.locator('#cwSaveAllPages').waitFor({state:'visible'});
  ok((await page.locator('#cwSaveAllPages').textContent()).includes('أجزاء الرسم'),'DXF: the button saves the parts');
  await page.locator('#cwSaveAllPages').click();await status(page,'حُفظ جزءان من الرسم ورُبطت بالأدوار بالترتيب');
  const floorIds=[await page.locator('#cwFloorSource0').inputValue(),await page.locator('#cwFloorSource1').inputValue()];
  ok(floorIds[0]&&floorIds[1]&&floorIds[0]!==floorIds[1],'DXF: each floor has its own part');
  ok((await page.locator('#cwFloorSource0 option:checked').textContent()).includes('الجزء 1 من 2')&&(await page.locator('#cwFloorSource1 option:checked').textContent()).includes('الجزء 2 من 2'),'DXF: the ground floor is part 1, the upper floor part 2');
  const after=await objects();
  ok(count(after,'original')===count(before,'original')+1&&count(after,'preview')===count(before,'preview')+2,'DXF: the file is stored once, each part drawn once');
  ok(JSON.stringify(sources.filter(s=>s.action==='upload').map(s=>s.page))==='[2,3]','DXF: the two parts are saved: '+JSON.stringify(sources));

  await page.locator('#cwSourceNorth').selectOption('up');
  await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
  await page.locator('#cwGenerateSource').waitFor({state:'visible'}).catch(async()=>{throw new Error('step 2 not reached: '+await page.locator('#cwStatus').textContent());});
  await page.locator('#cwGenerateSource').click();await page.locator('#cwConfirmGenerate').click();
  await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:45000});
  const sent=bodies.find(b=>b.action==='generate');
  ok(JSON.stringify(sent.source_read.scale)==='{"kind":"file"}','DXF: the read is scaled from the file: '+JSON.stringify(sent.source_read));
  ok(!sent.requirements.some(r=>/^site_/.test(r.metric)),'DXF: no plot size is asked for');
  const read=(await planReads()).at(-1);
  ok(read.floors.length===2&&read.floors.every(f=>f.dxf&&f.scale_text.includes('مذكورة في الملف')&&f.scale_text.includes('المليمتر')),'DXF: each floor is read at the file\'s scale: '+JSON.stringify(read.floors.map(f=>f.scale_text.slice(0,90))));
  ok(read.floors[0].text.includes('مجلس الرجال')&&!read.floors[0].text.includes('غرفة النوم الرئيسية')&&read.floors[1].text.includes('غرفة النوم الرئيسية'),'DXF: each floor\'s own room names reach its read: '+JSON.stringify(read.floors.map(f=>f.text)));
  // Live QA 2026-11-30 (N-2): each floor's rooms are measured from the file, not the picture.
  ok(JSON.stringify(read.floors.map(f=>f.rooms.map(r=>[r.name,r.rect[2],r.rect[3]])))==='[[["مجلس الرجال",10,16]],[["غرفة النوم الرئيسية",10,16]]]','DXF: each floor\'s rooms are measured from the file: '+JSON.stringify(read.floors.map(f=>f.rooms)));
  ok((await stats()).generation===generationBefore+1,'DXF: one paid job');
  await page.locator('#cwSourceOriginal img').waitFor({state:'visible',timeout:20000});
  ok((await page.locator('#cwSourceOriginal figcaption').textContent()).includes('الأصل من ملفك · الجزء 1 من 2'),'DXF: the review shows the drawn part beside the draft, named as a part');

  await page.locator('[data-step="1"]').click();
  await page.locator('#cwLevels').fill('1');
  await page.locator('#cwPlanFile').setInputFiles(path.join(dir,'no_units.dxf'));
  await status(page,'رسمنا الرسم كاملًا من ملفك');
  ok(await page.locator('#cwPdfPagePanel').isHidden(),'DXF: one floor, no part to pick');
  const assumed=await page.locator('#cwDxfUnits').textContent();
  ok(assumed.includes('افترضنا أنها السنتيمتر')&&assumed.includes('25.0 × 36.0 م'),'DXF: an assumed unit is said as one: '+assumed);
  ok(await page.locator('#cwDxfUnitPick').isVisible()&&await page.locator('#cwDxfUnit').inputValue()==='cm','DXF: the owner may correct it');
  await page.locator('#cwDxfUnit').selectOption('mm');
  ok((await page.locator('#cwDxfUnits').textContent()).includes('وحدة الرسم كما اخترتها: المليمتر. مقاس هذا الرسم 2.5 × 3.6 م'),'DXF: the size follows the owner\'s unit');
  await page.locator('#cwDxfUnitPick').scrollIntoViewIfNeeded();await snap('08-dxf-unit-question');
  ok(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth<=innerWidth),'DXF: no horizontal scroll at '+width);
  ok(errors.length===0,'DXF: no page errors: '+errors.join(' | '));
  await context.close();
}

// The size of a JPEG from its first frame header (SOF0/SOF2).
function jpegSize(buf){
  for(let i=2;i<buf.length-9;){
    if(buf[i]!==0xFF){i++;continue;}
    const marker=buf[i+1],length=buf.readUInt16BE(i+2);
    if(marker===0xC0||marker===0xC2)return [buf.readUInt16BE(i+7),buf.readUInt16BE(i+5)];
    i+=2+length;
  }
  return null;
}

// Review 2026-11-30 (#23): an image under the size limits was uploaded with its
// EXIF, though the panel promises the camera and location data are removed on
// the device. What leaves the browser now carries the pixels only, upright.
async function runSmallPhoto(browser,dir,width){
  const {context,page,errors,sources}=await signIn(browser,width,'صورة صغيرة '+width);
  await page.locator('#cwStartMode').selectOption('upload');
  ok((await page.locator('#cwUploadPanel').textContent()).includes('نحذف بيانات الكاميرا والموقع على جهازك قبل الرفع'),'#23: the panel promises it');
  await page.locator('#cwPlanFile').setInputFiles(path.join(dir,'small_gps.jpg'));
  await status(page,'المعاينة جاهزة');
  const ready=await page.locator('#cwSourceStatus').textContent();
  ok(!ready.includes('صغّرنا'),'#23: a small photo keeps its size');
  await page.locator('#cwNotPlanConfirm').check().catch(()=>{});
  await page.locator('#cwSaveSource').click();await status(page,'حُفظ الأصل');
  const [sent]=sources.filter(s=>s.action==='upload');
  const raw=Buffer.from(sent.data,'base64'),original=fs.readFileSync(path.join(dir,'small_gps.jpg'));
  ok(original.includes(Buffer.from('Exif\0\0'))&&original.includes(Buffer.from('ExamplePhone')),'#23: the file chosen carries camera and GPS data');
  ok(sent.media_type==='image/jpeg'&&raw[0]===0xFF&&raw[1]===0xD8,'#23: a JPEG is uploaded');
  ok(!raw.includes(Buffer.from('Exif\0\0'))&&!raw.includes(Buffer.from('ExamplePhone'))&&!raw.includes(Buffer.from('http://ns.adobe.com/xap')),'#23: no EXIF, camera or XMP data leaves the device');
  ok(JSON.stringify(jpegSize(raw))==='[600,800]','#23: upright as shown (EXIF orientation applied to the pixels): '+JSON.stringify(jpegSize(raw)));
  ok(ready.includes('حذفنا بيانات الكاميرا والموقع من الصورة على جهازك.'),'#23: and the owner is told: '+ready);
  ok(errors.length===0,'#23: no page errors: '+errors.join(' | '));
  await context.close();
}

// Owner 2026-12-11 («جرب بدون كتابة الوصف ارفع مخططات جاهزه»): a saved plan and no description.
// «التالي» answered «اكتب وصف المشروع أولًا.», while the designer takes the plan as the request.
// The plan read now sends the designer's stand-in (PLAN_BRIEF) for the empty description; asking
// for changes still needs the owner's words, and the stand-in never fills the description box.
async function runNoBrief(browser,dir,width){
  const {context,page,errors,bodies}=await signIn(browser,width,'مخطط بلا وصف '+width);
  await page.locator('#cwStartMode').selectOption('upload');
  // An upload names its type first (FB-01); over an uploaded plan the chip writes no example.
  await page.locator('#cwTypeChips [data-type="villa"]').click();
  await page.locator('#cwPlanFile').setInputFiles(path.join(dir,'clean.png'));
  await status(page,'المعاينة جاهزة');
  await page.locator('#cwNotPlanConfirm').check().catch(()=>{});
  await page.locator('#cwSaveSource').click();await status(page,'حُفظ الأصل');
  await page.locator('#cwSourceScale').selectOption('written');await page.locator('#cwSourceNorth').selectOption('up');
  await page.locator('#cwLevels').fill('1');
  ok(await page.locator('#cwBrief').inputValue()==='','no brief: nothing is typed in the description');
  await page.locator('#cwSourceMode').selectOption('revise');
  await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
  await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('اكتب في الوصف التعديلات التي تريدها على مخططك'));
  ok(await page.locator('#cwGenerateSource').isHidden(),'no brief: changes to a plan need the owner\'s words, said as such');
  await page.locator('#cwSourceMode').selectOption('preserve');
  await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
  await page.locator('#cwGenerateSource').waitFor({state:'visible'}).catch(async()=>{throw new Error('no brief: step 2 not reached: '+await page.locator('#cwStatus').textContent());});
  ok(!(await page.locator('#cwStatus').textContent()).includes('اكتب وصف المشروع'),'no brief: the saved plan is the request');
  await page.locator('#cwGenerateSource').click();await page.locator('#cwConfirmGenerate').click();
  await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:45000});
  const sent=bodies.find(b=>b.action==='generate');
  ok(sent&&sent.brief.startsWith('صمّم المبنى كما في مخططي المرفوع.')&&sent.source_mode==='preserve'&&sent.requirements.some(r=>r.metric==='level_count'),
     'no brief: the read is sent with the plan as its request: '+JSON.stringify(sent&&sent.brief.slice(0,60)));
  await page.locator('[data-step="1"]').click();
  ok(await page.locator('#cwBrief').inputValue()==='','no brief: the stand-in is never written into the description box');
  ok(errors.length===0,'no brief: no page errors: '+errors.join(' | '));
  await context.close();
}

async function run(browser,dir,width){
  const {context,page,errors,bodies,sources,snap}=await signIn(browser,width,'قراءة مخطط '+width);
  await page.locator('#cwType').selectOption('residential');
  await page.locator('#cwBrief').fill('قراءة مخطط فيلا سكنية من دورين من ملفي.');
  await page.locator('#cwWidth').fill('20');await page.locator('#cwDepth').fill('25');await page.locator('#cwLevels').fill('1');
  await page.locator('#cwStartMode').selectOption('upload');
  ok(await page.locator('#cwPlot').isHidden(),'U8: the plot section is hidden in upload mode');
  ok((await page.locator('#cwPlotNote').textContent()).includes('أخفينا قسم الأرض'),'U8: the page says why');
  // QA 2026-11-29: the flats and family fields do not apply to a plan read as drawn.
  ok(await page.locator('#cwResidential').isHidden(),'the apartment fields are hidden in upload mode');
  // B6: what a read of his file cannot take is said before anything is read or sent.
  const limits=page.locator('#cwUploadLimits'),asWritten='قراءة مخطط فيلا سكنية من دورين من ملفي.';
  ok(await limits.isHidden(),'B6: one floor and no basement, nothing to say');
  await page.locator('#cwLevels').fill('7');
  await limits.waitFor({state:'visible'});
  ok(await limits.textContent()==='نقرأ من مخططك حتى 6 أدوار (من الأرضي إلى الخامس)، وعدد الأدوار عندك 7؛ لن تبدأ القراءة بهذا العدد. اجعل عدد الأدوار 6 أو أقل، أو اختر «أصف مشروعي».','B6: seven floors are said up front: '+await limits.textContent());
  await page.locator('#cwLevels').fill('1');
  await limits.waitFor({state:'hidden'});
  await page.locator('#cwBrief').fill('قراءة مخطط فيلا سكنية من دورين مع قبو من ملفي.');
  await limits.waitFor({state:'visible'});
  ok(await limits.textContent()==='ذكرتَ قبوًا في وصفك؛ قراءة المخطط تبدأ من الدور الأرضي فما فوق، ومخطط القبو لا يُقرأ بعد، فلن يظهر القبو في المسودة.','B6: a basement is said up front: '+await limits.textContent());
  await limits.scrollIntoViewIfNeeded();await snap('00-upload-limits');
  await page.locator('#cwBrief').fill('قراءة مخطط فيلا سكنية من دورين بدون قبو من ملفي.');
  await limits.waitFor({state:'hidden'});
  await page.locator('#cwBrief').fill(asWritten);
  // With no plan saved yet, the refusal asks for the plan (not the scale), in a banner
  // inside the screen that covers neither the button pressed nor the page's end.
  await page.locator('#cwLevels').fill('2');   // as the description says («من دورين»)
  await page.locator('#cwConfirmed').check();
  // Measure in the submit event after validation, before a smooth scroll could
  // advance. The toast animates from below its final layout position.
  await page.locator('#cwBriefForm').evaluate(form=>{
    // A tap at the foot of the viewport must remain accessible on any font.
    form.querySelector('button[type=submit]').scrollIntoView({block:'end',behavior:'instant'});
    form.addEventListener('submit',event=>{
      const toast=document.getElementById('cwToast');
      const button=event.submitter.getBoundingClientRect();
      window.uploadRefusalGap=toast.hidden?null:toast.offsetTop-button.bottom;
    },{once:true});
  });
  await page.locator('#cwBriefForm button[type=submit]').click();
  await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('احفظ المخطط أو اختر ملفًا محفوظًا أولًا'));
  await page.waitForFunction(()=>{const box=document.querySelector('#cwToast');return !box.hidden&&box.textContent.includes('احفظ المخطط أو اختر ملفًا محفوظًا أولًا');});
  const gap=await page.evaluate(()=>window.uploadRefusalGap);
  ok(Number.isFinite(gap)&&gap>=0,'the refusal clears «التالي» immediately at '+width+'px, gap '+gap);
  // Confirm it stays clear after the banner animation and any layout changes.
  for(let last=-1,now=0;last!==now;){last=now;await delay(250);now=await page.evaluate(()=>document.querySelector('#designWorkspace').scrollTop);}
  const banner=await page.evaluate(()=>{const box=document.querySelector('#cwToast'),r=box.getBoundingClientRect(),b=document.querySelector('#cwBriefForm button[type=submit]').getBoundingClientRect();
    return {role:box.getAttribute('role'),top:r.top,bottom:r.bottom,left:r.left,right:r.right,h:innerHeight,w:innerWidth,button:{top:b.top,bottom:b.bottom}};});
  ok(banner.role==='alert'&&banner.top>=0&&banner.bottom<=banner.h&&banner.left>=0&&banner.right<=banner.w,'the refusal is shown in the viewport at '+width+'px: '+JSON.stringify(banner));
  ok(banner.button.bottom<=banner.top||banner.button.top>=banner.bottom,'the banner does not cover «التالي»: '+JSON.stringify(banner));
  await snap('00-refusal-banner');
  await page.locator('#cwToastClose').click();
  ok(await page.locator('#cwToast').isHidden(),'the banner closes');
  await page.locator('#cwLevels').fill('1');

  // U2: a 12 MP phone photo is reduced on the device and saved without its metadata.
  const generationBefore=(await stats()).generation;
  await page.locator('#cwPlanFile').setInputFiles(path.join(dir,'phone_12mp.jpg'));
  await status(page,'صغّرنا الصورة من 3024×4032 إلى 1932×2576');
  ok(await page.locator('#cwNotPlan').isHidden(),'U10: a photographed plan passes the plan check');
  await page.locator('#cwSourceStatus').scrollIntoViewIfNeeded();await snap('01-12mp-photo-reduced');
  await page.locator('#cwSaveSource').click();await status(page,'حُفظ الأصل');
  let stored=await objects();
  const originals=stored.filter(o=>o.key.endsWith('/original'));
  ok(originals.length>=1&&originals.every(o=>!o.exif&&o.bytes<=5*1024*1024),'U2/U12: stored photo has no EXIF and fits 5 MB');
  ok(!(await page.locator('#cwStatus').getAttribute('class')||'').includes('bad'),'no red error after the save');

  // U10: a picture that is not a plan needs the owner's confirmation before saving.
  await page.locator('#cwPlanFile').setInputFiles(path.join(dir,'not_a_plan.jpg'));
  await page.locator('#cwNotPlan').waitFor({state:'visible'});
  ok(await page.locator('#cwSaveSource').isDisabled(),'U10: saving waits for the confirmation');
  await snap('02-not-a-plan-warning');
  await page.locator('#cwNotPlanConfirm').check();
  ok(await page.locator('#cwSaveSource').isEnabled(),'U10: the owner can still save after confirming');

  // U4: two floors confirmed -> map one page of the PDF to each floor.
  await page.locator('#cwLevels').fill('2');
  await page.locator('#cwFloorMap').waitFor({state:'visible'});
  await page.locator('#cwPlanFile').setInputFiles(path.join(dir,'two_floors.pdf'));
  await page.locator('#cwSaveAllPages').waitFor({state:'visible'});
  const preview=await page.locator('#cwSourcePreview').evaluate(img=>new Promise(r=>{const i=new Image();i.onload=()=>r(Math.max(i.naturalWidth,i.naturalHeight));i.src=img.src;}));
  ok(preview===2576,'U6: a PDF page is rendered at the 2576 px read size, got '+preview);
  await page.locator('#cwSaveAllPages').click();await status(page,'حُفظت صفحتان ورُبطت بالأدوار بالترتيب');
  const floorIds=[await page.locator('#cwFloorSource0').inputValue(),await page.locator('#cwFloorSource1').inputValue()];
  ok(floorIds[0]&&floorIds[1]&&floorIds[0]!==floorIds[1],'U4: each floor has its own saved page');
  ok((await page.locator('#cwFloorSource1 option:checked').textContent()).includes('الصفحة 2 من 2'),'U4: the upper floor is page 2');
  stored=await objects();
  const pdfOriginals=stored.filter(o=>o.key.endsWith('/original')&&o.bytes<200000&&o.bytes>500).length;
  const previews=stored.filter(o=>o.key.endsWith('/preview')).length;
  ok(previews===originals.length+2&&stored.filter(o=>o.key.endsWith('/original')).length===originals.length+1,
     'U12: the PDF is stored once for its two pages ('+JSON.stringify(stored.map(o=>o.key.split('/').slice(1).join('/')))+')');
  void pdfOriginals;

  // U5: the read asks how the drawing is scaled and where north is.
  await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
  await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('اختر كيف نضبط مقياس الرسم'));
  ok(true,'U5: the scale question is required');
  await page.locator('#cwSourceScale').selectOption('known');await page.locator('#cwScaleKnown').waitFor({state:'visible'});
  await page.locator('#cwScaleLabel').fill('عرض المجلس');await page.locator('#cwScaleMeters').fill('٥٫٥');
  await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
  await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('أين الشمال'));
  ok(true,'U5: the north question is required');
  await page.locator('#cwSourceNorth').selectOption('arrow');
  await page.locator('#cwSourceAxes').scrollIntoViewIfNeeded();await snap('03-floor-map-scale-north');
  // QA 2026-11-29: read from a known length (or the dimensions on the drawing), the plot's
  // width and depth are not demanded (acs_plan_sources asks for them only for «extent»).
  await page.locator('#cwWidth').fill('');await page.locator('#cwDepth').fill('');
  // FB-01 re-review: an uploaded plan names its type first, from «ما نوع مبناك؟» (the form's
  // own «نوع المبنى» list was left as it opened); nothing is read or paid before.
  await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
  await status(page,UPLOAD_TYPE);
  ok(await page.locator('#cwGenerateSource').isHidden()&&(await stats()).generation===generationBefore,'no type: no read and nothing paid');
  ok(await page.evaluate(()=>document.activeElement?.closest('#cwTypeChips')!==null),'no type: the chips are offered');
  await page.locator('#cwTypeChips [data-type="villa"]').click();
  ok(await page.locator('#cwBrief').inputValue()===asWritten,'the chip keeps the owner\'s own words');
  await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();

  // U13: step 2 and the paid confirmation speak of a read, one per floor.
  await page.locator('#cwGenerateSource').waitFor({state:'visible'});
  ok((await page.locator('[data-step-panel="2"] .cw-card h2').first().textContent())==='قراءة مخططك','U13: step 2 title');
  ok((await page.locator('#cwGenerateSource').textContent())==='قراءة المخطط وحفظ مسودة','U13: step 2 button');
  await snap('04-step2-read');
  await page.locator('#cwGenerateSource').click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
  const dialog=await page.locator('#cwPaidConfirm').textContent();
  ok(dialog.includes('قراءة مخططك بالذكاء الاصطناعي؟')&&dialog.includes('سيُقرأ دوران: قراءة واحدة لكل دور (قراءتان)')&&dialog.includes('من نصف دقيقة إلى دقيقتين')&&dialog.includes('نحو خمس دقائق')&&!dialog.includes('20 إلى 30 ثانية')&&dialog.includes('سنتات'),'U13: confirmation names reads, time and cost: '+dialog);
  await snap('05-paid-confirm');
  await page.locator('#cwCancelGenerate').click();
  await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('لم تبدأ القراءة'));
  ok((await stats()).generation===generationBefore,'cancel starts nothing');
  await page.locator('#cwGenerateSource').click();await page.locator('#cwConfirmGenerate').click();
  await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:45000});
  const sent=bodies.find(b=>b.action==='generate');
  ok(sent.source_id===floorIds[0]&&JSON.stringify(sent.source_read.floors)===JSON.stringify([{source_id:floorIds[0],level:0},{source_id:floorIds[1],level:1}]),'U4: one request maps both floors');
  ok(JSON.stringify(sent.source_read.scale)===JSON.stringify({kind:'known',label:'عرض المجلس',meters:5.5})&&sent.source_read.north==='arrow','U5: answers are sent');
  ok(sent.max_provider_calls===4,'U4: at most two reads per floor');
  ok(sent.building_type==='villa','the chosen type is sent with the read');
  ok(!sent.requirements.some(r=>/^site_/.test(r.metric))&&sent.requirements.some(r=>r.metric==='level_count'),'U5: the plot size is left out, the floor count kept');
  ok((await stats()).generation===generationBefore+1,'one paid job');
  // U13: the read is reviewed beside its original, named as a read.
  await page.locator('#cwSourceOriginal img').waitFor({state:'visible',timeout:20000});
  ok((await page.locator('#cwSourceOriginal figcaption').textContent()).includes('الأصل من ملفك'),'U13: original beside the draft');
  ok((await page.locator('#cwRevision option:checked').textContent()).includes('مقروء من ملفك')||(await page.locator('#cwRevision').textContent()).includes('مقروء من ملفك'),'U13: version name');
  await page.locator('#cwSourceOriginal').scrollIntoViewIfNeeded();await snap('06-review-original-beside-draft');
  ok(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth<=innerWidth),'no horizontal scroll at '+width);

  // U12: the uploader deletes a saved file (two taps).
  await page.locator('[data-step="1"]').click();
  await page.locator('#cwSavedSource').selectOption(floorIds[1]);
  await page.locator('#cwDeleteSource').click();await status(page,'سيُحذف الملف');
  await page.locator('#cwDeleteSource').click();await status(page,'حُذف الملف من المشروع');
  ok(!(await page.locator('#cwSavedSource option').allTextContents()).some(t=>t.includes('الصفحة 2 من 2')),'U12: the page is gone from the list');
  // Live QA 2026-11-30: after a reload «أعرف طول عنصر» kept its kind but the element and
  // its length came back empty, and the design was refused for them. They come back too.
  await page.reload();
  await page.waitForFunction(()=>document.querySelector('#cwScaleLabel')?.value==='عرض المجلس',null,{timeout:20000});
  // The length as the page keeps it once typed (its digits written in Latin).
  ok(await page.locator('#cwSourceScale').inputValue()==='known'&&['٥٫٥','5.5'].includes(await page.locator('#cwScaleMeters').inputValue())
     &&await page.locator('#cwScaleKnown').getAttribute('hidden')===null,'the known length comes back with its kind after a reload');
  await page.locator('#cwSavedSource option').nth(1).waitFor({state:'attached'});
  const keptPages=await page.locator("#cwSavedSource option").evaluateAll(opts=>opts.map(el=>el.value).sort());
  // Saved pages are optional for a text project. A list outage is recoverable
  // locally and must not erase a saved scale or force a second upload.
  let drops=0;
  await page.route('**/workspace/plan-source',route=>{
    const q=route.request();
    if(q.method()==='POST'&&q.postDataJSON()?.action==='list'&&drops++===0)return route.abort();
    return route.fallback();
  });
  await page.reload();
  await page.locator('[data-step="1"]').click();
  await page.locator('#cwRetrySources').waitFor({state:'visible'});
  ok((await page.locator('#cwScaleLabel').inputValue())==='عرض المجلس'&&await page.locator('#cwSourceNorth').inputValue()==='arrow',
     'a second reload keeps the dimensions and north even if the list is offline');
  ok(!(await page.locator('#cwStatus').innerText()).includes('تعذّر'),'the entire project is not reported as failed');
  await page.locator('#cwScaleLabel').fill('عرض المجلس بعد المراجعة');
  const priorWrites=sources.length;
  await page.locator('#cwRetrySources').click();
  await page.locator('#cwRetrySources').waitFor({state:'hidden'});
  const recovered=await page.locator('#cwSavedSource option').evaluateAll(opts=>opts.map(el=>el.value).sort());
  ok(drops===2&&sources.length===priorWrites&&JSON.stringify(keptPages)===JSON.stringify(recovered),
    'a single retry recovers only the remaining saved files without writing');
  ok(await page.locator('#cwScaleLabel').inputValue()==='عرض المجلس بعد المراجعة','retry preserves newer input');
  ok(errors.length===0,'no page errors: '+errors.join(' | '));
  await context.close();
}

(async()=>{
  const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-upload-ui-'));
  inputs(tmp);
  const child=spawn(PY,['tests/remediation/connected_workspace_browser_server.py','--port',String(PORT),'--database',path.join(tmp,'plans.sqlite3')],{cwd:ROOT,stdio:['ignore','pipe','pipe']});
  let log='';child.stdout.on('data',b=>log=(log+b).slice(-8000));child.stderr.on('data',b=>log=(log+b).slice(-8000));
  let browser;
  try{
    let ready=false;for(let i=0;i<60;i++){try{if((await fetch('http://127.0.0.1:'+PORT+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
    assert.ok(ready,'fixture backend did not start: '+log);
    // Which images carry metadata to remove on the device (#23), as the server sees it.
    const {carriesMetadata}=await import(require('node:url').pathToFileURL(path.join(PUB,'app','ui','plan-upload.mjs')).href);
    for(const [name,media,tagged] of [['phone_12mp.jpg','image/jpeg',true],['small_gps.jpg','image/jpeg',true],['clean.jpg','image/jpeg',false],
                                      ['clean.png','image/png',false],['texted.png','image/png',true]])
      ok(carriesMetadata(new Uint8Array(fs.readFileSync(path.join(tmp,name))),media)===tagged,'#23: '+name+(tagged?' carries':' carries no')+' metadata');
    browser=await PW.launch();
    for(const width of [393,1280])await run(browser,tmp,width);
    await runSmallPhoto(browser,tmp,393);
    await runNoBrief(browser,tmp,393);
    for(const width of [393,1280])await runDxf(browser,tmp,width);
    console.log('plan upload browser: '+checks+' checks passed');
  }catch(e){console.error(e);console.error(log.slice(-3000));process.exitCode=1;}
  finally{await browser?.close();child.kill();fs.rmSync(tmp,{recursive:true,force:true});}
})();
