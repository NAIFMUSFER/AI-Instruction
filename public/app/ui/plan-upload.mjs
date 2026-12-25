// Project-scoped original + explicit PDF page selection. No automatic paid calls.
// A plan read from the owner's file is approved as a transcription of it.
// The owner's file is saved under an ASCII name (live 2026-11-30, ui/file-names.mjs).
import {savedFileName} from './file-names.mjs';
import {journey} from '../core/journey.mjs';
import {namesBasement} from '../core/brief-program.mjs';
export const TRANSCRIPTION={
  concept:'راجعت هذه النسخة وأعتمدها تخطيطيًا فقط. هذا لا يُعد اعتمادًا إنشائيًا أو تصريحًا للتنفيذ.',
  confirm:'أعتمد هذه النسخة كمخطط مقروء من ملفي (نقل مبدئي): الأبواب والنوافذ المرئية فقط مرسومة، ولم يُتحقق من الإنارة أو مسارات الوصول. هذا لا يُعد اعتمادًا إنشائيًا أو تصريحًا للتنفيذ.',
  ready:'المخطط مقروء من ملفك؛ الأبواب والنوافذ المرئية فقط مرسومة. الملاحظات الاستشارية لا تمنع اعتماده كنسخة منقولة مبدئية.',
  approved:'حُفظ اعتماد المخطط المقروء من ملفك كنسخة منقولة مبدئية. يمكنك الآن تحويلها أو تصديرها.',
  issues:{PLAN_SOURCE_TRANSCRIPTION:'مخطط مقروء من ملفك',DOOR_NOT_VISIBLE:'باب غير ظاهر في ملفك',PATH_NOT_VISIBLE:'مسار وصول غير ظاهر في ملفك',LIGHTING_NOT_DECLARED:'نقاط الإنارة لم تُحدَّد بعد',TRANSCRIPTION_ACKNOWLEDGEMENT_REQUIRED:'أكد اعتماد المخطط كنسخة مقروءة من ملفك',
    // Review 2026-12-01 #9 (acs_residential_access.entry_findings): they block a read's approval.
    NO_EXTERIOR_DOOR:'لا باب خارجي في الدور الأرضي',ROOM_UNREACHABLE:'فراغ لا يُوصل إليه بباب مرسوم'},
};
// Limits shared with the engine (acs_plan_sources / acs_upload_security):
// 5 MB stored file, 40 MP and 12000 px per side at most, and the vision read's
// 2576 px long side. Larger photos are downscaled here before upload.
export const LIMITS={file:5*1024*1024,image:25*1024*1024,pixels:40000000,side:12000,read:2576,preview:2*1024*1024};
const UNUSABLE='لا يمكن استخدام هذا الملف كما هو: ';
// A DXF is drawn by the server (acs_plan_dxf): the owner picks a part of it as
// a PDF page is picked. A DWG cannot be opened; the steps are AutoCAD's own words
// (the same text as acs_plan_dxf.DWG_MESSAGE).
export const DXF='image/vnd.dxf';
export const DWG_MESSAGE='ملفات DWG لا نفتحها مباشرة. في أوتوكاد افتح الملف ثم: «Save As» (حفظ باسم) ← من «Files of type» اختر «AutoCAD 2018 DXF (*.dxf)» ← «Save». أو اطبعه PDF: «Plot» (طباعة) ← في «Printer/plotter» اختر «DWG To PDF.pc3» ← «OK». ثم ارفع الملف الناتج.';
export const UNIT_AR={mm:'المليمتر',cm:'السنتيمتر',dm:'الديسيمتر',m:'المتر',in:'البوصة',ft:'القدم'};
const TO_M={mm:.001,cm:.01,dm:.1,m:1,in:.0254,ft:.3048};
// The drawing's size in metres, as the page shows it ("25.0 × 36.0 م").
export function cadSize(sizeDu,unit){return TO_M[unit]&&Array.isArray(sizeDu)?(sizeDu[0]*TO_M[unit]).toFixed(1)+' × '+(sizeDu[1]*TO_M[unit]).toFixed(1)+' م':'';}
// The file's unit stands when the file or its written dimensions say it; else the owner's answer is asked.
export function unitStated(units){return units?.source==='file'||units?.source==='dimensions';}
export function isDwg(name,magic){const s=String.fromCharCode(...magic.subarray(0,6));return /\.dwg$/i.test(name||'')||/^AC10\d\d$/.test(s);}
export function isDxf(name,head){return /\.dxf$/i.test(name||'')||head.startsWith('AutoCAD Binary DXF')||/SECTION/.test(head)&&/HEADER|CLASSES|TABLES|BLOCKS|ENTITIES/.test(head);}
// U10: a free check on the preview before anything is paid. A floor plan is
// mostly background with straight horizontal/vertical lines and little colour;
// a photo of a room or a person is not. Measured in Chromium on the review
// inputs: plans, the sketch and the photographed plan >= 0.73 straight edges
// and <= 0.17 saturation; the non-plan photo 0.50 and 0.43. A page with
// almost no lines also warns.
export function planLikeness(source){
  const scale=Math.min(1,256/Math.max(source.naturalWidth||source.width,source.naturalHeight||source.height));
  const w=Math.max(8,Math.round((source.naturalWidth||source.width)*scale)),h=Math.max(8,Math.round((source.naturalHeight||source.height)*scale));
  const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;
  const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(source,0,0,w,h);
  const data=ctx.getImageData(0,0,w,h).data,lum=new Float32Array(w*h);let sat=0;
  for(let i=0;i<w*h;i++){const r=data[4*i],g=data[4*i+1],b=data[4*i+2],mx=Math.max(r,g,b);lum[i]=.299*r+.587*g+.114*b;sat+=(mx-Math.min(r,g,b))/Math.max(1,mx);}
  let straight=0,edges=0;
  for(let y=1;y<h-1;y++)for(let x=1;x<w-1;x++){const gx=lum[y*w+x+1]-lum[y*w+x-1],gy=lum[(y+1)*w+x]-lum[(y-1)*w+x];if(Math.abs(gx)+Math.abs(gy)>60){edges++;if(Math.abs(gx)>3*Math.abs(gy)||Math.abs(gy)>3*Math.abs(gx))straight++;}}
  canvas.width=canvas.height=0;
  const ortho=straight/Math.max(1,edges),colour=sat/(w*h),density=edges/(w*h);
  // Density only rules out an (almost) empty page; a sparse drawing is still a plan.
  return {plan:ortho>=.62&&colour<=.3&&density>=.004,ortho,colour,density};
}
// Said once an image's metadata is removed (review 2026-11-30, #23), as the panel promises.
export const STRIPPED='حذفنا بيانات الكاميرا والموقع من الصورة على جهازك.';
// What the server keeps of an image (acs_plan_sources._JPEG_KEEP_APP, _PNG_KEEP);
// anything else is metadata: camera, GPS, XMP, comments, text chunks, an EXIF
// orientation. A file that cannot be walked counts as carrying some.
const JPEG_KEEP={0xE0:['JFIF\0','JFXX\0'],0xE2:['ICC_PROFILE\0'],0xEE:['Adobe']};
const PNG_KEEP=new Set(['IHDR','PLTE','IDAT','IEND','tRNS','gAMA','cHRM','sRGB','iCCP','sBIT','pHYs','bKGD']);
const ascii=(b,i,n)=>String.fromCharCode(...b.subarray(i,i+n));
const has=(b,text)=>{const t=[...text].map(c=>c.charCodeAt(0));outer:for(let i=0;i+t.length<=b.length;i++){for(let j=0;j<t.length;j++)if(b[i+j]!==t[j])continue outer;return true;}return false;};
export function carriesMetadata(b,media){
  // EXIF or XMP anywhere (a JPEG may append a second image with its own EXIF after its end).
  if(has(b,'Exif\0\0')||has(b,'http://ns.adobe.com/xap/'))return true;
  if(media==='image/jpeg'){
    for(let i=2;i+4<=b.length;){
      if(b[i]!==0xFF)return true;
      const m=b[i+1];
      if(m===0xFF){i++;continue;}
      if(m===0xDA)return false;
      if((m>=0xD0&&m<=0xD7)||m===0x01){i+=2;continue;}
      const length=(b[i+2]<<8)|b[i+3];
      if(length<2||m===0xFE)return true;
      if(m>=0xE0&&m<=0xEF&&!(JPEG_KEEP[m]||[]).some(p=>ascii(b,i+4,p.length)===p))return true;
      i+=2+length;
    }
    return true;
  }
  if(media==='image/png'){
    for(let i=8;i+12<=b.length;){
      const length=((b[i]<<24)>>>0)+(b[i+1]<<16)+(b[i+2]<<8)+b[i+3],kind=ascii(b,i+4,4);
      if(!PNG_KEEP.has(kind))return true;
      i+=12+length;
      if(kind==='IEND')return i<b.length;
    }
    return true;
  }
  if(media==='image/webp'){
    for(let i=12;i+8<=b.length;){
      const kind=ascii(b,i,4),length=b[i+4]|(b[i+5]<<8)|(b[i+6]<<16)|((b[i+7]<<24)>>>0);
      if(kind==='EXIF'||kind==='XMP ')return true;
      i+=8+length+(length&1);
    }
    return false;
  }
  return true;
}
export function createPlanUpload(root,{storageKey,onError,onOk=()=>{},ownerText=text=>text}) {
  const $=id=>root.querySelector('#'+id),MAX=LIMITS.file;
  let floorMap=[],file=null,pdf=null,preview64=null,rows=[],selected=null,epoch=0,ready=false,uploadId=null,objectUrl=null,uploading=false,opening=false;
  let cad=null,dxfData=null,unitPicked=false;const cadPages=new Map();   // the chosen DXF: its parts, each drawn once
  // page_ui3#0: a file chosen (or another page of it) and not saved yet. Until it is saved, or a
  // saved drawing is picked instead, nothing is read: the read would take the drawing before it.
  let unsaved='';
  let askId=null;   // the drawing just saved whose floor is asked about (#cwFloorAsk)
  function node(tag,text,parent){const n=document.createElement(tag);if(text!=null)n.textContent=text;if(parent)parent.append(n);return n;}
  const section=node('section');section.className='cw-source';section.id='cwSource';
  section.innerHTML=`<label for="cwStartMode">كيف تبدأ؟</label><select id="cwStartMode"><option value="describe">أصف مشروعي</option><option value="upload">عندي مخطط جاهز أرفعه</option></select>
  <div id="cwUploadPanel" hidden><p id="cwPlotNote" class="cw-muted">في وضع رفع المخطط ننقل مخططك كما رسمته، لذلك أخفينا قسم الأرض والارتدادات والمواقف. عرض الأرض وعمقها يبقيان للمقياس.</p><p class="cw-muted">صورة أو PDF أو ملف أوتوكاد DXF حتى 5 ميغابايت. نصغّر الصور الكبيرة ونحذف بيانات الكاميرا والموقع على جهازك قبل الرفع. ملف DWG احفظه أولًا بصيغة DXF أو PDF من أوتوكاد.</p>
  <p class="cw-muted">للمخطط المفروش، اختر التصميم الكامل من مخططك ثم راجع الأبعاد والفتحات ومواضع الأثاث مقابل الأصل. القراءة السريعة تنقل الفراغات والفتحات دون الأثاث. بعد فتح المجسّم تجد «لوحة عرض معمارية» ضمن «صورة واقعية».</p>
  <label for="cwPlanFile">ملف المخطط</label><input id="cwPlanFile" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,.dxf,.dwg,application/pdf,image/png,image/jpeg,image/webp,image/vnd.dxf,application/dxf,image/vnd.dwg" data-mutate>
  <div id="cwPdfPagePanel" hidden><label id="cwPdfPageLabel" for="cwPdfPage">الصفحة المطلوب استخدامها</label><select id="cwPdfPage" data-mutate></select></div>
  <img id="cwSourcePreview" alt="معاينة صفحة المخطط المختارة" hidden><p id="cwDxfUnits" class="cw-muted" hidden></p>
  <div id="cwDxfUnitPick" hidden><label for="cwDxfUnit">وحدة الرسم في ملف DXF</label><select id="cwDxfUnit" data-mutate><option value="mm">مليمتر</option><option value="cm">سنتيمتر</option><option value="m">متر</option><option value="in">بوصة</option><option value="ft">قدم</option></select></div><div id="cwNotPlan" class="cw-warning" role="alert" hidden><p>لا يبدو هذا الملف مخططًا: ألوانه كثيرة وخطوطه قليلة الاستقامة. قراءة المخطط تستخدم طلبات للذكاء الاصطناعي، فتأكد أنه مخطط قبل المتابعة.</p><label class="cw-check"><input id="cwNotPlanConfirm" type="checkbox" data-mutate>تأكدت أن الملف مخطط وأريد حفظه وقراءته</label></div><p id="cwSourceStatus" role="status" aria-live="polite"></p>
  <button id="cwSaveSource" type="button" class="cw-primary" data-mutate disabled>حفظ المخطط في المشروع</button>
  <div id="cwSourceListIssue" class="cw-warning" role="status" hidden>
    <span id="cwSourceListText"></span>
    <button type="button" id="cwRetrySources">أعد تحميل قائمة المخططات</button>
  </div>
  <label for="cwSavedSource">مخطط محفوظ في هذا المشروع</label><select id="cwSavedSource" data-mutate><option value="">اختر مخططًا</option></select><button id="cwDownloadSource" type="button" disabled>تنزيل الملف الأصلي</button><button id="cwDeleteSource" type="button" data-mutate disabled>حذف الملف من المشروع</button>
  <div id="cwUploadLimits" class="cw-warning" role="status" hidden></div>
  <div id="cwFloorMap" class="cw-floor-map" hidden><h3>أي مخطط لكل دور؟</h3><p class="cw-muted">أكدت أكثر من دور: اختر لكل دور صفحة أو صورة أو جزءًا محفوظًا من رسم DXF، بدءًا من الدور الأرضي. يُقرأ كل دور مرة واحدة ضمن الطلب نفسه.</p><p id="cwFloorWhole" class="cw-muted" hidden>وإن كانت الأدوار كلها في صورة واحدة فاضغط «صمّم المشروع من مخططي المرفوع»: يقرأ المصمم الأدوار كلها منها.</p><div id="cwFloorRows"></div><div id="cwFloorAsk" class="cw-floor-ask" role="group" aria-label="دور المخطط الذي حفظته" hidden></div><button id="cwSaveAllPages" type="button" data-mutate hidden>حفظ صفحات الملف وربطها بالأدوار بالترتيب</button></div>
  <fieldset id="cwSourceAxes" class="cw-source-axes"><legend>المقياس والاتجاه في الرسم</legend>
  <label for="cwSourceScale">كيف نضبط المقياس؟</label><select id="cwSourceScale" data-mutate><option value="">اختر طريقة</option><option value="file" hidden>من ملف DXF نفسه (وحدته ومقاسه)</option><option value="extent">حدود الرسم هي حدود الأرض (العرض × العمق أعلاه)</option><option value="known">أعرف طول عنصر واحد في الرسم</option><option value="written">الأبعاد مكتوبة على الرسم</option></select>
  <div id="cwScaleKnown" hidden><label for="cwScaleLabel">ما العنصر؟</label><input id="cwScaleLabel" maxlength="80" autocomplete="off" placeholder="مثال: عرض المجلس" data-mutate><label for="cwScaleMeters">طوله بالمتر</label><input id="cwScaleMeters" inputmode="decimal" autocomplete="off" placeholder="مثال: 5" data-mutate></div>
  <label for="cwSourceNorth">أين الشمال في الرسم؟</label><select id="cwSourceNorth" data-mutate><option value="">اختر الاتجاه</option><option value="up">أعلى الصفحة</option><option value="down">أسفل الصفحة</option><option value="left">يسار الصفحة</option><option value="right">يمين الصفحة</option><option value="arrow">اقرأ سهم الشمال من الرسم</option></select></fieldset>
  <label for="cwSourceMode">ماذا نفعل بالمخطط؟</label><select id="cwSourceMode" data-mutate><option value="preserve">قراءة التوزيع الحالي للمراجعة</option><option value="revise">اقتراح تعديلات حسب وصفي</option><option value="complete">قراءة المخطط ثم إكمال الأبواب (تصميم كامل)</option></select>
  <label class="cw-check"><input id="cwPlanReread" type="checkbox" data-mutate>اقرأ الملف من جديد حتى لو قُرئ من قبل (قراءة جديدة بالذكاء الاصطناعي)</label>
  <p class="cw-muted">القراءة لا تضمن دقة كل العناصر؛ ستراجع المسودة بجانب الأصل قبل اعتمادها. الملف الذي قُرئ من قبل بالطلب نفسه تُستعمل قراءته السابقة مجانًا، فتبقى مقاساته كما هي.</p></div>`;
  root.querySelector('#cwBriefForm > h2').after(section);
  function notice(text){$('cwSourceStatus').textContent=text;}
  async function api(body){
    const session=await window.ACS_AUTH.freshSession();if(!session)throw new Error('انتهت جلسة الدخول. أعد الدخول قبل رفع الملف.');
    return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace/plan-source',body,session.access_token,90000);
  }
  // A slow list fetch must not replace a newly chosen file, or make an
  // unrelated edit wipe the saved floor mapping before we can validate it.
  let pendingChoice=null,listGeneration=0;
  function persist(){
    $('cwConfirmed').checked=false;
    try{localStorage.setItem(storageKey(),JSON.stringify({id:pendingChoice?pendingChoice.id:selected,floors:pendingChoice?pendingChoice.floors:floorMap,mode:$('cwStartMode').value,policy:$('cwSourceMode').value,scale:$('cwSourceScale').value,scaleLabel:$('cwScaleLabel').value.slice(0,80),scaleMeters:$('cwScaleMeters').value.slice(0,16),north:$('cwSourceNorth').value,unit:unitPicked?$('cwDxfUnit').value:null}));}catch(e){}
  }
  function selectSource(id){selected=rows.some(r=>r.id===id)?id:null;$('cwSavedSource').value=selected||'';$('cwDownloadSource').disabled=!selected;armDelete(false);showCad();}
  // The DXF in use: the file just chosen (before it is saved), else the saved part(s) the read will use.
  function chosenRows(){const ids=levels()>1?floorMap:[selected];return ids.map(id=>rows.find(r=>r.id===id)).filter(Boolean);}
  function cadInUse(){
    const saved=chosenRows();
    if(saved.length&&saved.every(r=>r.media_type===DXF&&r.cad_view)){
      const view=saved[0].cad_view,rect=view.rect||[0,0,0,0];
      return {units:view.units,note:view.note,size:[rect[2]-rect[0],rect[3]-rect[1]]};
    }
    if(cad&&dxfData&&!saved.length)return {units:cad.units,note:cad.note,size:cad.views?.[(cad.page||1)-1]?.size_du};
    return null;
  }
  // Under the preview: the drawing's unit and size; the unit is asked only when the file does not say it.
  function showCad(){
    const info=cadInUse(),scale=$('cwSourceScale'),option=scale.querySelector('option[value="file"]');
    option.hidden=!info&&!(cad&&dxfData);
    // A saved picture or PDF chosen for the read: «from the DXF» no longer applies.
    if(!info&&!(cad&&dxfData)&&chosenRows().length&&scale.value==='file')scale.value='';
    $('cwDxfUnits').hidden=!info;$('cwDxfUnitPick').hidden=!info||unitStated(info.units);
    if(!info)return;
    const asked=!unitStated(info.units);
    if(asked&&!unitPicked&&UNIT_AR[info.units?.code])$('cwDxfUnit').value=info.units.code;
    const unit=$('cwDxfUnit').value;
    $('cwDxfUnits').textContent=asked&&unitPicked?'وحدة الرسم كما اخترتها: '+UNIT_AR[unit]+'. مقاس هذا الرسم '+cadSize(info.size,unit)+'.':info.note;
  }
  // Two taps: the first asks, the second deletes. Only the member who uploaded a file can delete it.
  function armDelete(on){const b=$('cwDeleteSource');b.dataset.armed=String(on);b.textContent=on?'تأكيد حذف الملف نهائيًا':'حذف الملف من المشروع';b.disabled=!selected||uploading||opening;}
  function renderRows(){
    $('cwSavedSource').replaceChildren();const blank=node('option','اختر مخططًا',$('cwSavedSource'));blank.value='';
    for(const row of rows){const o=node('option',label_(row),$('cwSavedSource'));o.value=row.id;}
    selectSource(selected);renderFloors();
  }
  function releasePreview(){if(objectUrl)URL.revokeObjectURL(objectUrl);objectUrl=null;$('cwSourcePreview').hidden=true;$('cwSourcePreview').removeAttribute('src');}
  function base64(bytes){let s='';for(let i=0;i<bytes.length;i+=32768)s+=String.fromCharCode(...bytes.subarray(i,i+32768));return btoa(s);}
  // One part of the DXF drawn by the server (free: no AI call), each part fetched once.
  async function drawPart(page){
    const current=++epoch;ready=false;sync();notice(page===1?'جارٍ قراءة ملف DXF ورسمه… هذه الخطوة مجانية.':'جارٍ رسم الجزء المختار من الملف…');
    let got=cadPages.get(page);
    if(!got){got=await api({action:'inspect',name:file.name,media_type:DXF,data_base64:dxfData,page});if(current!==epoch)return;cadPages.set(page,got);}
    if(current!==epoch)return;
    cad=got.cad;const select=$('cwPdfPage');
    if(select.options.length!==cad.page_count){
      select.replaceChildren();
      for(const view of cad.views){const size=unitStated(cad.units)||cad.units?.code?cadSize(view.size_du,cad.units.code):'';const o=node('option',view.label+(size?' · '+size:''),select);o.value=view.page;}
    }
    select.value=String(page);$('cwPdfPageLabel').textContent='الجزء المطلوب من الرسم';$('cwPdfPagePanel').hidden=cad.page_count<2;
    $('cwSourcePreview').src='data:'+got.preview_media_type+';base64,'+got.preview_base64;$('cwSourcePreview').hidden=false;
    $('cwNotPlan').hidden=true;ready=true;uploadId=crypto.randomUUID();showCad();renderFloors();onOk();
    const parts=cad.page_count-1;
    notice((parts>1&&page===1?'في الملف '+(parts===2?'جزءان منفصلان':parts+' أجزاء منفصلة')+' (أدوار مرسومة متجاورة غالبًا)؛ اختر الجزء المطلوب أو استخدم الرسم كاملًا. ':'')+'رسمنا '+cad.label+' من ملفك. احفظه ثم راجع المتطلبات.');
  }
  async function renderPage(){
    if(cad&&dxfData)return drawPart(Number($('cwPdfPage').value)||1);
    if(!pdf)return;const current=++epoch;ready=false;sync();notice('جارٍ تجهيز الصفحة المختارة…');
    const page=await pdf.getPage(Number($('cwPdfPage').value));const vp0=page.getViewport({scale:1});
    if(!Number.isFinite(vp0.width)||!Number.isFinite(vp0.height)||vp0.width<=0||vp0.height<=0)throw new Error('أبعاد صفحة PDF غير صالحة.');
    const vp=page.getViewport({scale:LIMITS.read/Math.max(vp0.width,vp0.height)});
    const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.ceil(vp.width));canvas.height=Math.max(1,Math.ceil(vp.height));
    try{
      await page.render({canvasContext:canvas.getContext('2d'),viewport:vp}).promise;
      if(current!==epoch)return;
      // The read sees this page at its 2576 px limit; quality steps down only to fit 2 MB.
      let data='';for(const q of [.92,.85,.75,.6]){data=canvas.toDataURL('image/jpeg',q);if(data.length*3/4<=LIMITS.preview*.97)break;}preview64=data.split(',')[1];
      $('cwSourcePreview').src=data;$('cwSourcePreview').hidden=false;ready=true;uploadId=crypto.randomUUID();flag(canvas);
      notice('الصفحة '+$('cwPdfPage').value+' من '+pdf.numPages+' جاهزة. احفظها ثم راجع المتطلبات.');
    }finally{canvas.width=canvas.height=0;page.cleanup();sync();}
  }
  async function chooseFile(){
    pendingChoice=null;
    unsaved=$('cwPlanFile').files[0]?.name||'';
    ++epoch;ready=false;uploadId=null;preview64=null;cad=null;dxfData=null;unitPicked=false;cadPages.clear();file=null;selectSource(null);persist();releasePreview();$('cwNotPlan').hidden=true;sync();
    if(pdf){await pdf.destroy();pdf=null;}$('cwPdfPagePanel').hidden=true;$('cwPdfPageLabel').textContent='الصفحة المطلوب استخدامها';$('cwPdfPage').replaceChildren();renderFloors();
    if($('cwSourceScale').value==='file'){$('cwSourceScale').value='';persist();}   // a DXF chosen next takes it again
    file=$('cwPlanFile').files[0]||null;if(!file){notice('');return;}
    if(!file.size)throw new Error('الملف فارغ. اختر ملف المخطط مرة أخرى.');
    notice('جارٍ فتح الملف…');const current=epoch;
    const magic=new Uint8Array(await file.slice(0,12).arrayBuffer());
    if(isDwg(file.name,magic))throw new Error(UNUSABLE+DWG_MESSAGE);
    if(isDxf(file.name,new TextDecoder('latin1').decode(await file.slice(0,512).arrayBuffer()))){
      if(file.size>MAX)throw new Error(UNUSABLE+'ملف DXF أكبر من 5 ميغابايت. احذف منه الطبقات غير اللازمة (الأثاث، التشجير، التهشير) واحفظه من جديد، أو اطبعه PDF، ثم ارفعه.');
      dxfData=base64(new Uint8Array(await file.arrayBuffer()));if(current!==epoch)return;
      // A DXF knows its own size: «من ملف DXF نفسه» is the scale unless the owner picked another.
      const scale=$('cwSourceScale');scale.querySelector('option[value="file"]').hidden=false;if(!scale.value)scale.value='file';$('cwScaleKnown').hidden=scale.value!=='known';
      await drawPart(1);persist();return;
    }
    const isPdf=String.fromCharCode(...magic.subarray(0,5))==='%PDF-';
    if(file.size>(isPdf?MAX:LIMITS.image))throw new Error(isPdf?'اختر ملف PDF لا يتجاوز 5 ميغابايت.':'اختر صورة لا تتجاوز 25 ميغابايت؛ نصغّرها إلى 5 ميغابايت قبل الرفع.');
    if(isPdf){
      const pdfjs=await import('/vendor/pdfjs@4.10.38/pdf.min.mjs');pdfjs.GlobalWorkerOptions.workerSrc='/vendor/pdfjs@4.10.38/pdf.worker.min.mjs';
      const loading=pdfjs.getDocument({data:await file.arrayBuffer(),isEvalSupported:false});
      let locked=false;loading.onPassword=()=>{locked=true;loading.destroy();};
      let doc;try{doc=await loading.promise;}catch(e){
        // pdf.js reports in English; the owner gets the reason and the way out.
        throw new Error(locked||e?.name==='PasswordException'?UNUSABLE+'ملف PDF محمي بكلمة مرور. أزل الحماية واحفظ نسخة مفتوحة ثم ارفعها.':UNUSABLE+'تعذّر فتح ملف PDF؛ يبدو تالفًا أو غير مكتمل. صدّره من جديد ثم ارفعه.');
      }
      if(current!==epoch){await doc.destroy();return;}
      if(doc.numPages>200){await doc.destroy();throw new Error('ملف PDF يتجاوز 200 صفحة. ارفع الصفحات المطلوبة في ملف أصغر.');}
      pdf=doc;$('cwPdfPage').replaceChildren();for(let i=1;i<=pdf.numPages;i++){const o=node('option','الصفحة '+i,$('cwPdfPage'));o.value=i;}
      $('cwPdfPagePanel').hidden=false;await renderPage();renderFloors();
    }else{
      const png=magic[0]===137&&magic[1]===80,jpg=magic[0]===255&&magic[1]===216;
      const webp=String.fromCharCode(...magic.subarray(0,4))==='RIFF'&&String.fromCharCode(...magic.subarray(8,12))==='WEBP';
      if(!png&&!jpg&&!webp)throw new Error('الملف ليس صورة مدعومة أو PDF أو ملف DXF.');
      objectUrl=URL.createObjectURL(file);const img=$('cwSourcePreview');img.src=objectUrl;
      await img.decode();if(current!==epoch)return;
      if(img.naturalWidth*img.naturalHeight>LIMITS.pixels||Math.max(img.naturalWidth,img.naturalHeight)>LIMITS.side)throw new Error('أبعاد الصورة أكبر من 40 مليون بكسل أو 12000 بكسل للضلع. صدّر صورة أصغر.');
      img.dataset.media=png?'image/png':jpg?'image/jpeg':'image/webp';
      const before=[img.naturalWidth,img.naturalHeight];
      // An image with any metadata is redrawn from its pixels on the device, whatever
      // its size (review 2026-11-30, #23: a small photo left with its camera and GPS
      // data): only the pixels are uploaded, upright as shown. One with none, under
      // the limits, is uploaded as it is.
      const tagged=carriesMetadata(new Uint8Array(await file.arrayBuffer()),img.dataset.media);if(current!==epoch)return;
      if(Math.max(...before)>LIMITS.read||file.size>MAX||tagged){
        file=await downscale(img,file,png);if(current!==epoch)return;
        releasePreview();objectUrl=URL.createObjectURL(file);img.src=objectUrl;await img.decode();if(current!==epoch)return;
        img.dataset.media=file.type;
      }
      img.hidden=false;ready=true;uploadId=crypto.randomUUID();flag(img);onOk();
      notice((before[0]!==img.naturalWidth?'صغّرنا الصورة من '+before.join('×')+' إلى '+img.naturalWidth+'×'+img.naturalHeight+' بكسل على جهازك (حد قراءة المخطط). ':'')+(tagged?STRIPPED+' ':'')+'المعاينة جاهزة. احفظ المخطط ثم راجع المتطلبات.');sync();
    }
  }
  // Long side at most 2576 px (the vision read's limit), re-encoded from pixels:
  // no camera or GPS metadata leaves the device. A drawing stays PNG unless that
  // is still over 5 MB; a photo becomes JPEG. Every image goes through here.
  async function downscale(img,source,png){
    const scale=Math.min(1,LIMITS.read/Math.max(img.naturalWidth,img.naturalHeight));
    const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(img.naturalWidth*scale));canvas.height=Math.max(1,Math.round(img.naturalHeight*scale));
    const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0,canvas.width,canvas.height);
    const blob=(type,q)=>new Promise(r=>canvas.toBlob(r,type,q));
    try{
      let out=png?await blob('image/png'):null;
      for(const q of [.9,.82,.72,.6]){if(out&&out.size<=MAX)break;out=await blob('image/jpeg',q);}
      if(!out||out.size>MAX)throw new Error('تعذّر تصغير الصورة إلى 5 ميغابايت. صدّرها بدقة أقل ثم أعد الرفع.');
      const name=out.type==='image/jpeg'?source.name.replace(/\.(png|webp|jpe?g)$/i,'')+'.jpg':source.name;
      return new File([out],name,{type:out.type});
    }finally{canvas.width=canvas.height=0;}
  }
  function flag(source){let plan=true;try{plan=planLikeness(source).plan;}catch(e){}$('cwNotPlan').hidden=plan;$('cwNotPlanConfirm').checked=false;}
  // Owner journey 2026-11-30: the panel said «عرض الأرض وعمقها يبقيان للمقياس» and offered
  // «(العرض × العمق أعلاه)» while the designer-first page keeps those fields behind
  // «التوليد السريع… (متقدم)». The words follow what the owner can see.
  function plotWords(){
    const hidden=root.classList?.contains('cw-designer-first')&&!root.classList.contains('cw-quick-open');
    $('cwPlotNote').textContent='في وضع رفع المخطط ننقل مخططك كما رسمته، لذلك أخفينا قسم الأرض والارتدادات والمواقف. '
      +(hidden?'عرض الأرض وعمقها يلزمان للمقياس فقط إن اخترت أن حدود الرسم هي حدود الأرض: اكتبهما في وصفك (مثل «على أرض 30 × 28 م»).'
        :'عرض الأرض وعمقها (الحقلان أعلاه) يلزمان للمقياس فقط إن اخترت أن حدود الرسم هي حدود الأرض.');
    const extent=$('cwSourceScale').querySelector('option[value="extent"]');
    if(extent)extent.textContent='حدود الرسم هي حدود الأرض ('+(hidden?'العرض × العمق كما في وصفك':'العرض × العمق أعلاه')+')';
  }
  // The quick generator's fields open and close with the root's classes.
  if(typeof MutationObserver==='function')new MutationObserver(plotWords).observe(root,{attributes:true,attributeFilter:['class']});
  // the status bar may be in the member's studio panel meanwhile (ui/member-studio-panel.mjs): read from the page
  function sync(){plotWords();const blocked=uploading||opening||root.getAttribute('aria-busy')==='true'||!root.ownerDocument.getElementById('cwRecoverJob').hidden;$('cwSaveSource').disabled=blocked||!ready||(!$('cwNotPlan').hidden&&!$('cwNotPlanConfirm').checked);for(const id of ['cwStartMode','cwPlanFile','cwPdfPage','cwSavedSource','cwSourceMode','cwSourceScale','cwSourceNorth','cwScaleLabel','cwScaleMeters','cwDxfUnit','cwPlanReread'])$(id).disabled=blocked;$('cwDeleteSource').disabled=blocked||!selected;}
  $('cwStartMode').addEventListener('change',()=>{$('cwUploadPanel').hidden=$('cwStartMode').value!=='upload';renderFloors();persist();});
  $('cwLevels')?.addEventListener('input',renderFloors);
  $('cwBrief')?.addEventListener('input',()=>limits());
  $('cwSourceMode').addEventListener('change',persist);
  $('cwNotPlanConfirm').addEventListener('change',sync);
  $('cwSourceScale').addEventListener('change',()=>{$('cwScaleKnown').hidden=$('cwSourceScale').value!=='known';persist();});
  // The known length is kept with its kind (live QA 2026-11-30: after a reload «أعرف
  // طول عنصر» came back with an empty name and length, and the design was refused).
  $('cwScaleLabel').addEventListener('input',persist);$('cwScaleMeters').addEventListener('input',persist);
  $('cwSourceNorth').addEventListener('change',persist);
  $('cwDxfUnit').addEventListener('change',()=>{unitPicked=true;showCad();persist();});
  async function prepare(fn){opening=true;sync();try{await fn();}catch(e){ready=false;releasePreview();notice(e.message);onError(e);}finally{opening=false;sync();}}
  $('cwPlanFile').addEventListener('change',()=>{
    if($('cwPlanFile').files?.length)journey('brief_started',{surface:'workspace',project:window.ACS?.projectId});   // a file attached to the brief
    prepare(chooseFile);
  });
  $('cwPdfPage').addEventListener('change',()=>{unsaved=file?.name||unsaved;selectSource(null);persist();prepare(renderPage);});
  $('cwSavedSource').addEventListener('change',()=>{unsaved='';ready=false;releasePreview();selectSource($('cwSavedSource').value);persist();sync();const row=rows.find(r=>r.id===selected);askId=selected;renderAsk();notice(row?(levels()<2?'سيستخدم الطلب '+(row.media_type===DXF?label_(row):row.name+' · الصفحة '+row.page)+'.':floorMap.includes(row.id)?'«'+label_(row)+'» مخطط '+FLOORS[floorMap.indexOf(row.id)]+'.':'«'+label_(row)+'» غير مربوط بأي دور بعد. اختر دوره في «أي مخطط لكل دور؟».')+' يمكنك تنزيل الأصل للمراجعة.':'اختر مخططًا محفوظًا أو ارفع ملفًا جديدًا.');});
  // Floors (U4): one saved source per floor, ground first; one read per floor.
  const FLOORS=['الدور الأرضي','الدور الأول','الدور الثاني','الدور الثالث','الدور الرابع','الدور الخامس'];
  function levels(){const n=parseInt(String($('cwLevels')?.value||'').replace(/[٠-٩]/g,d=>'٠١٢٣٤٥٦٧٨٩'.indexOf(d)),10);return Number.isFinite(n)?Math.max(1,Math.min(FLOORS.length,n)):1;}
  // B6: what a read of his file cannot take is said before anything is read: more storeys
  // than it reads (acs_plan_sources.MAX_FLOORS refused them only at the start), and a
  // basement his brief names (floors are read from the ground floor up).
  function limits(){
    const asked=parseInt(String($('cwLevels')?.value||'').replace(/[٠-٩]/g,d=>'٠١٢٣٤٥٦٧٨٩'.indexOf(d)),10),box=$('cwUploadLimits');
    const lines=[];
    if(Number.isFinite(asked)&&asked>FLOORS.length)lines.push('نقرأ من مخططك حتى '+FLOORS.length+' أدوار (من الأرضي إلى الخامس)، وعدد الأدوار عندك '+asked+'؛ لن تبدأ القراءة بهذا العدد. اجعل عدد الأدوار '+FLOORS.length+' أو أقل، أو اختر «أصف مشروعي».');
    if(namesBasement($('cwBrief')?.value))lines.push('ذكرتَ قبوًا في وصفك؛ قراءة المخطط تبدأ من الدور الأرضي فما فوق، ومخطط القبو لا يُقرأ بعد، فلن يظهر القبو في المسودة.');
    box.replaceChildren();for(const line of lines)node('p',line,box);
    box.hidden=$('cwStartMode').value!=='upload'||!lines.length;
  }
  function renderFloors(){
    limits();
    const n=levels(),map=$('cwFloorMap');map.hidden=$('cwStartMode').value!=='upload'||n<2;
    const designer=$('cwDesigner');$('cwFloorWhole').hidden=!designer||designer.hidden;   // one picture of every floor: the designer reads it
    floorMap=floorMap.slice(0,n).map(id=>rows.some(r=>r.id===id)?id:null);
    $('cwFloorRows').replaceChildren();
    for(let i=0;i<n;i++){
      const label=node('label',FLOORS[i],$('cwFloorRows'));label.htmlFor='cwFloorSource'+i;
      const select=node('select',null,$('cwFloorRows'));select.id='cwFloorSource'+i;select.dataset.floor=i;select.dataset.mutate='';
      node('option','اختر صفحة أو صورة',select).value='';
      for(const row of rows){const o=node('option',label_(row),select);o.value=row.id;}
      select.value=floorMap[i]||'';select.addEventListener('change',()=>{floorMap[i]=select.value||null;askId=null;renderAsk();persist();showCad();});
    }
    renderAsk();
    $('cwSaveAllPages').hidden=filePages().length<2||n<2;
    $('cwSaveAllPages').textContent=pdf||!cad?'حفظ صفحات الملف وربطها بالأدوار بالترتيب':'حفظ أجزاء الرسم وربطها بالأدوار بالترتيب';
  }
  // page_ui3#0: a drawing saved to correct another took the next floor, or none, and the page only
  // said it was saved. Its floor is said here, and one press puts it in the place of the one it corrects.
  function renderAsk(){
    const box=$('cwFloorAsk'),row=rows.find(r=>r.id===askId),at=floorMap.indexOf(askId);
    const others=floorMap.map((id,floor)=>({floor,row:rows.find(r=>r.id===id)})).filter(o=>o.row&&o.row!==row);
    box.replaceChildren();box.hidden=levels()<2||!row||!others.length;if(box.hidden)return;
    node('p',at<0?'«'+label_(row)+'» غير مربوط بأي دور، فلن يُقرأ. إن كان تصحيحًا لمخطط دور فضعه مكانه:'
      :'«'+label_(row)+'» مربوط ب'+FLOORS[at]+'. إن كان تصحيحًا لمخطط دور آخر فضعه مكانه:',box);
    for(const other of others){
      const button=node('button','بدل «'+label_(other.row)+'» في '+FLOORS[other.floor],box);button.type='button';button.dataset.mutate='';
      button.addEventListener('click',()=>{
        if(uploading||opening)return;
        if(at>=0)floorMap[at]=null;floorMap[other.floor]=row.id;askId=null;renderFloors();persist();showCad();
        notice('صار «'+label_(row)+'» مخطط '+FLOORS[other.floor]+' بدل «'+label_(other.row)+'».'+(at>=0&&at<levels()?' اختر مخطط '+FLOORS[at]+' إن كان له مخطط.':''));
        ($('cwFloorSource'+other.floor)||$('cwSavedSource')).focus();
      });
    }
  }
  // The owner answers how the drawing is scaled and where north is (U5).
  function axes(){
    const kind=$('cwSourceScale').value,north=$('cwSourceNorth').value;
    if(!kind)throw new Error('اختر كيف نضبط مقياس الرسم قبل القراءة: حدود الأرض، أو طول عنصر معروف، أو الأبعاد المكتوبة.');
    if(!north)throw new Error('اختر أين الشمال في الرسم، أو اطلب قراءة سهم الشمال.');
    if(kind==='file'){
      const info=cadInUse();
      if(!info)throw new Error('«من ملف DXF نفسه» يصلح حين يكون مخطط كل دور من ملف DXF محفوظ. اختر طريقة أخرى لضبط المقياس.');
      if(unitStated(info.units))return {scale:{kind},north};
      if(!info.units?.code&&!unitPicked)throw new Error('لم نعرف وحدة رسم ملف DXF. اختر الوحدة تحت المعاينة قبل القراءة.');
      return {scale:{kind,units:$('cwDxfUnit').value},north};
    }
    if(kind!=='known')return {scale:{kind},north};
    const label=$('cwScaleLabel').value.trim(),meters=Number($('cwScaleMeters').value.replace(/[٠-٩]/g,d=>'٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[٫,]/,'.'));
    if(!label||!(meters>=0.3&&meters<=200))throw new Error('اكتب اسم العنصر المعروف وطوله بالمتر (بين 0.3 و200).');
    return {scale:{kind,label,meters},north};
  }
  function label_(row){return row.name+(row.media_type==='application/pdf'?' · الصفحة '+row.page+' من '+row.page_count:row.media_type===DXF?' · '+(row.cad_view?.label||'الجزء '+row.page):'');}
  function mapFloor(id){const n=levels();if(n<2)return;if(!floorMap.includes(id)){const free=[...Array(n).keys()].find(i=>!floorMap[i]);if(free!==undefined)floorMap[free]=id;}renderFloors();persist();}
  async function saveCurrent(){
    notice('جارٍ رفع المخطط وحفظ الأصل…');
    const body=cad&&dxfData?{action:'upload',source_id:uploadId,name:file.name,media_type:DXF,data_base64:dxfData,page:Number($('cwPdfPage').value)||1}
      :{action:'upload',source_id:uploadId,name:file.name,media_type:pdf?'application/pdf':$('cwSourcePreview').dataset.media,data_base64:base64(new Uint8Array(await file.arrayBuffer())),page:pdf?Number($('cwPdfPage').value):1};
    if(pdf)body.preview_base64=preview64;
    let result;
    try{result=await api(body);}catch(e){journey('failed',{surface:'workspace',code:e?.code,project:window.ACS?.projectId});throw e;}
    rows=[result.source,...rows.filter(r=>r.id!==result.source.id)];selected=result.source.id;unsaved='';askId=null;renderRows();mapFloor(selected);persist();
    return result.source;
  }
  // The pages of a PDF, or the parts of a DXF (page 1 is its whole drawing), in order.
  function filePages(){return pdf?[...Array(pdf.numPages).keys()].map(i=>i+1):cad&&dxfData&&cad.page_count>2?[...Array(cad.page_count-1).keys()].map(i=>i+2):[];}
  $('cwSaveAllPages').addEventListener('click',async()=>{
    const pages=filePages();if(!pages.length||uploading)return;const n=Math.min(levels(),pages.length),parts=!pdf;floorMap=[];
    try{
      for(let i=0;i<n;i++){$('cwPdfPage').value=String(pages[i]);await renderPage();uploading=true;sync();floorMap[i]=(await saveCurrent()).id;uploading=false;}
      renderFloors();persist();notice((parts?(n===2?'حُفظ جزءان من الرسم':'حُفظت '+n+' أجزاء من الرسم'):(n===2?'حُفظت صفحتان':'حُفظت '+n+' صفحات'))+' ورُبطت بالأدوار بالترتيب. عدّل الربط أعلاه إن لزم، ثم راجع المتطلبات.');
    }catch(e){notice('توقف حفظ الصفحات. الصفحات المحفوظة تبقى في القائمة؛ أكمل الربط أو أعد المحاولة. '+(e?.message||''));onError(e);}
    finally{uploading=false;sync();}
  });
  $('cwSaveSource').addEventListener('click',async()=>{
    if(!file||!ready||$('cwSaveSource').disabled)return;ready=false;uploading=true;sync();
    try{
      const saved=await saveCurrent(),n=levels(),at=floorMap.indexOf(saved.id);
      askId=saved.id;renderAsk();
      notice('حُفظ الأصل في المشروع'+(n<2?'':at>=0?' ورُبط ب'+FLOORS[at]:' ولم يُربط بأي دور، لأن لكل دور مخططًا')+'. راجع المتطلبات ثم تابع لاستخدام المخطط.');onOk();
    }catch(e){
      // A refused file stays refused: say why and that it cannot be used, not "retry".
      const refused=e?.status>=400&&e?.status<500&&['INVALID_PLAN_SOURCE','INPUT_LIMIT'].includes(e?.code);
      ready=!refused;notice(refused?(/[\u0600-\u06FF]/.test(e.message||'')&&e.message.startsWith(UNUSABLE)?e.message:UNUSABLE+(e.message||'')):'لم يتأكد حفظ الملف. أعد المحاولة؛ الرفع لا يبدأ أي طلب للذكاء الاصطناعي.');
      if(!refused)onError(e);
    }
    finally{uploading=false;sync();}
  });
  $('cwDeleteSource').addEventListener('click',async()=>{
    if(!selected)return;if($('cwDeleteSource').dataset.armed!=='true'){armDelete(true);notice('سيُحذف الملف وصفحاته المحفوظة من المشروع. النسخ المقروءة منه تبقى، ولن يمكن تنزيل الأصل بعدها.');return;}
    const id=selected;uploading=true;sync();
    try{await api({action:'delete',source_id:id});rows=rows.filter(r=>r.id!==id);selected=null;renderRows();persist();notice('حُذف الملف من المشروع. النسخ المقروءة منه محفوظة كما هي.');onOk();}
    catch(e){notice(/[\u0600-\u06FF]/.test(e?.message||'')?e.message:'لم يُحذف الملف. حاول لاحقًا.');}
    finally{uploading=false;armDelete(false);sync();}
  });
  $('cwDownloadSource').addEventListener('click',async()=>{
    if(!selected)return;try{const data=await api({action:'download',source_id:selected});const bin=atob(data.data_base64),raw=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)raw[i]=bin.charCodeAt(i);const url=URL.createObjectURL(new Blob([raw],{type:data.media_type}));const a=node('a',null,document.body);a.href=url;a.download=savedFileName(data.name,'ACS-plan-source');a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);}catch(e){onError(e);}
  });
  // U13: upload-specific wording for step 2, the paid confirmation, and the review.
  const STEP2={title:'قراءة مخططك',lead:'سنقرأ مخططك المحفوظ ونحوّله إلى مسودة تراجعها مقابل الأصل. لا يُختار هنا برنامج أو بديل.',note:'القراءة بالذكاء الاصطناعي، مجانًا في الفترة التجريبية، وتبدأ بعد تأكيدك: قراءة واحدة لكل دور، من نصف دقيقة إلى دقيقتين عادةً لكل قراءة، وقد تبلغ نحو خمس دقائق للدور إن أُعيدت قراءته.'};
  let step2Saved=null;
  function step2(uploaded){
    const card=root.querySelector('[data-step-panel="2"] .cw-step-intro')||root.querySelector('[data-step-panel="2"] .cw-card');if(!card)return;
    const h=card.querySelector('h2'),p=[...card.querySelectorAll('p')];
    step2Saved??={title:h?.textContent,lines:p.map(n=>n.textContent)};
    if(h)h.textContent=uploaded?STEP2.title:step2Saved.title;
    p.forEach((n,i)=>{n.textContent=uploaded?(i===0?STEP2.lead:i===1?STEP2.note:n.textContent):step2Saved.lines[i];});
    const go=$('cwGenerateSource');if(go)go.textContent={revise:'قراءة المخطط واقتراح التعديلات',complete:'قراءة المخطط وإكمال الأبواب'}[$('cwSourceMode').value]||'قراءة المخطط وحفظ مسودة';
  }
  // Which drawing is read, by its name (and its floor): before he pays, and beside the button that reads.
  function named(source){
    const row=id=>rows.find(r=>r.id===id),name=id=>'«'+(row(id)?label_(row(id)):'المخطط المحفوظ')+'»',floors=source?.source_read?.floors;
    const used=floors?floors.map(f=>f.source_id):[source?.source_id];
    return (floors?'المخططات: '+floors.map(f=>FLOORS[f.level]+' من '+name(f.source_id)).join('، '):'المخطط: '+name(source?.source_id))+'.'
      +(row(selected)&&!used.includes(selected)?' أما '+name(selected)+' فمحفوظ في مشروعك ولن يُستخدم في هذه القراءة.':'');
  }
  // Said instead of reading the drawing before the one he chose.
  function unsavedLine(){
    if(!unsaved)return '';
    const page=Number($('cwPdfPage').value)||1,part=cad&&dxfData&&page>1?' ('+(cad.views?.[page-1]?.label||'الجزء '+page)+')':pdf&&pdf.numPages>1?' (الصفحة '+page+')':'';
    if(opening)return 'ما زلنا نفتح ملف «'+unsaved+'». انتظر حتى تظهر المعاينة، ثم احفظه وتابع.';
    return 'ملف «'+unsaved+'»'+part+' لم يُحفظ في المشروع، فلن يُقرأ. '
      +(ready?'اضغط «حفظ المخطط في المشروع» ثم تابع'+(rows.length?'، أو اختر مخططًا من «مخطط محفوظ في هذا المشروع» لتتابع به.':'.')
        :'السبب مكتوب تحت اختيار الملف. اختر ملفًا آخر'+(rows.length?'، أو مخططًا من «مخطط محفوظ في هذا المشروع» لتتابع به.':'.'));
  }
  // page_ui2#4: after a plan read that failed, the way on is this panel with the drawing that was
  // read, not the description box, which may be empty. Returns the line that says what to press.
  function reread(){
    if($('cwStartMode').value!=='upload'){$('cwStartMode').value='upload';$('cwStartMode').dispatchEvent(new Event('change'));}
    section.scrollIntoView?.({block:'start'});$('cwSavedSource').focus({preventScroll:true});
    const next=root.querySelector('#cwBriefForm button[type=submit]')?.firstChild?.textContent.trim()||'التالي';
    let source=null;try{source=api_.command();}catch(e){return e.message;}
    return named(source)+' راجع المقياس والشمال، ثم أكد المتطلبات واضغط «'+next+'» لنقرأه من جديد، أو ارفع ملفًا أوضح.';
  }
  function confirm(source){
    const n=levels(),max=Math.min(12,2*n);
    return {title:'قراءة مخططك بالذكاء الاصطناعي؟',go:'ابدأ القراءة',sent:'جارٍ إرسال طلب قراءة المخطط وحفظ رقم المهمة…',
      text:named(source)+' '+(n>2?'سيُقرأ '+n+' أدوار: قراءة واحدة لكل دور ('+n+' قراءات). ':n===2?'سيُقرأ دوران: قراءة واحدة لكل دور (قراءتان). ':'ستُقرأ صفحة المخطط المختارة: قراءة واحدة. ')
        // Measured on the live reads (2026-11-26..30): one read 10 to 50 s for a plain
        // drawing, about 100 to 150 s for a dense coloured villa plan; a floor read
        // twice took 203 to 307 s. The dialog promised 20 to 30 s (live QA 2026-11-30: 208 and 232 s).
        +'تستغرق كل قراءة عادةً من نصف دقيقة إلى دقيقتين (المخطط الملوّن الكثيف أطول)، وإن أُعيدت قراءة دور فقد تبلغ نحو خمس دقائق، وقيمة القراءة نحو 5 إلى 7 سنتات، مجانًا في الفترة التجريبية. إن لم تكتمل قراءة دور تُعاد مرة واحدة فقط، بحد أقصى '+max+' قراءات. يمكنك مغادرة الصفحة والعودة لمتابعتها.'};
  }
  // Step 3: the original beside the draft, the owner's answers, suggested changes.
  let reviewEpoch=0;const previews=new Map();
  async function review(data,level=0){
    const host=root.querySelector('.cw-drawing');if(!host)return;const current=++reviewEpoch;
    let box=$('cwSourceOriginal');const info=data?.plan_source;
    if(!info){box?.remove();$('cwSuggested')?.remove();return;}
    if(!box){box=node('figure');box.id='cwSourceOriginal';box.className='cw-original';(host.querySelector('#cwPlan')||host.firstChild).after(box);}
    const floor=info.floors.find(f=>f.level===level)||info.floors[0];
    const saved=rows.find(r=>r.id===floor?.source_id);   // a DXF part is named as a part, not a page
    box.replaceChildren();node('figcaption','الأصل من ملفك'+(saved?.media_type===DXF?' · '+(saved.cad_view?.label||'جزء من رسم DXF'):floor?.page?' · الصفحة '+floor.page:'')+(info.north?' · الشمال: '+({up:'أعلى',down:'أسفل',left:'يسار',right:'يمين',arrow:'من سهم الرسم'}[info.north]||'')+(info.north==='arrow'&&info.north_read?' ('+({up:'أعلى',down:'أسفل',left:'يسار',right:'يمين',unknown:'لم يُقرأ'}[info.north_read]||'')+')':''):''),box);
    try{
      if(!previews.has(floor.source_id))previews.set(floor.source_id,api({action:'preview',source_id:floor.source_id}));
      const p=await previews.get(floor.source_id);if(current!==reviewEpoch)return;
      const img=node('img',null,box);img.alt='الأصل المرفوع لهذا الدور';img.src='data:'+p.media_type+';base64,'+p.data_base64;
    }catch(e){previews.delete(floor?.source_id);node('p','تعذّر عرض الأصل (ربما حُذف الملف). المسودة محفوظة كما هي.',box).className='cw-muted';}
    let list=$('cwSuggested');
    if(info.suggested_changes?.length){
      if(!list){list=node('section');list.id='cwSuggested';list.className='cw-card';host.closest('.cw-review')?.after(list);}
      list.replaceChildren();node('h2','التعديلات المقترحة على مخططك',list);const ul=node('ul',null,list);
      for(const item of info.suggested_changes)node('li',ownerText(item),ul);   // «bath-small-1: أضيف باب S» reads as room and wall
    }else list?.remove();
  }
  async function listSaved(){
    const generation=++listGeneration,prior=rows,scope=storageKey();
    const current=()=>generation===listGeneration&&storageKey()===scope;
    const hint=$('cwSourceListIssue'),retry=$('cwRetrySources');
    retry.disabled=true;
    $('cwSourceListText').textContent='جارٍ تحميل المخططات المحفوظة…';
    try{
      const data=await api({action:'list'});
      if(!current())return;
      if(!Array.isArray(data?.sources))throw new Error('INVALID_SOURCE_LIST');
      // An upload/delete completed while fetching. Ask for the current list
      // once the write is visible instead of undoing it in this tab.
      if(rows!==prior)return listSaved();
      rows=data.sources;
      if(pendingChoice){
        selected=pendingChoice.id;
        floorMap=pendingChoice.floors;
        pendingChoice=null;
      }
      renderRows();sync();
      hint.hidden=true;
    }catch(e){
      if(!current())return;
      if(e?.status===401||e?.status===403||e?.code==='AUTH_REQUIRED')throw e;
      $('cwSourceListText').textContent='تعذّر تحميل قائمة المخططات المحفوظة. أعد المحاولة قبل رفع الملف نفسه.';
      hint.hidden=false;
    }finally{if(current())retry.disabled=false;}
  }
  $('cwRetrySources').addEventListener('click',()=>listSaved().catch(onError));
  function restore(){
    let saved;
    try{saved=JSON.parse(localStorage.getItem(storageKey())||'null');}catch{}
    // The mode change persists the form. Restore the scale, north and page
    // choices first so a second reload keeps them even on an offline phone.
    pendingChoice={id:saved?.id||null,floors:Array.isArray(saved?.floors)?saved.floors:[]};
    if(['revise','complete'].includes(saved?.policy))$('cwSourceMode').value=saved.policy;
    if(saved?.scale)$('cwSourceScale').value=saved.scale;
    if(typeof saved?.scaleLabel==='string')$('cwScaleLabel').value=saved.scaleLabel.slice(0,80);
    if(typeof saved?.scaleMeters==='string')$('cwScaleMeters').value=saved.scaleMeters.slice(0,16);
    $('cwScaleKnown').hidden=$('cwSourceScale').value!=='known';
    if(saved?.north)$('cwSourceNorth').value=saved.north;
    if(UNIT_AR[saved?.unit]){$('cwDxfUnit').value=saved.unit;unitPicked=true;}
    if(saved?.mode==='upload'){
      $('cwStartMode').value='upload';
      $('cwStartMode').dispatchEvent(new Event('change'));
    }
    showCad();sync();
    return listSaved();
  }
  const api_={
    sync,step2,confirm,review,restore,named,reread,
    isRead(){return $('cwStartMode').value==='upload';},
    // ``whole``: the designer's start. Live QA 2026-12-11: one picture holding every floor,
    // with «عدد الأدوار» 2, could go nowhere: each floor needed its own page. The designer
    // reads every floor one drawing shows (acs_agent_designer._plan_block), so with no
    // second page chosen the one drawing goes as it is. The quick read takes one floor per
    // page and still asks for each; its refusal says where one picture is read whole.
    command({whole=false}={}){
      if($('cwStartMode').value!=='upload')return {};
      // The plan comes first (QA 2026-11-29: with nothing saved the owner was asked
      // about the scale); then the scale and north of the saved drawing.
      const n=levels(),mode=$('cwSourceMode').value;
      // Review 2026-12-01 #12: a file read before is not read again unless the owner asks.
      const again=$('cwPlanReread').checked?{reread:true}:{};
      const waiting=unsavedLine();if(waiting)throw new Error(waiting);
      if(!rows.length||n<2&&!selected)throw new Error('احفظ المخطط أو اختر ملفًا محفوظًا أولًا.');
      if(n<2)return {source_id:selected,source_mode:mode,source_read:axes(),...again};
      const floors=[...Array(n).keys()].map(i=>floorMap[i]),chosen=[...new Set(floors.filter(Boolean))];
      if(whole&&chosen.length<2&&(chosen[0]||selected))return {source_id:chosen[0]||selected,source_mode:mode,source_read:axes(),...again};
      const designer=$('cwDesigner'),oneImage=designer&&!designer.hidden?' وإن كانت الأدوار كلها في صورة واحدة فاضغط «صمّم المشروع من مخططي المرفوع»: يقرأ المصمم الأدوار كلها منها.':'';
      const missing=floors.findIndex(id=>!id);if(missing>=0)throw new Error('اختر مخطط '+FLOORS[missing]+' في «أي مخطط لكل دور؟» قبل المتابعة.'+oneImage);
      if(new Set(floors).size!==n)throw new Error('اختر صفحة مختلفة لكل دور.'+oneImage);
      return {source_id:floors[0],source_mode:mode,source_read:{...axes(),floors:floors.map((source_id,level)=>({source_id,level}))},...again};
    },
    // Read with the drawing's own dimensions (or one known length), the plot's width
    // and depth are not needed (acs_plan_sources._scale asks for them only for «extent»).
    plotOptional(){return $('cwStartMode').value==='upload'&&$('cwSourceScale').value!=='extent';},
    calls(){const n=$('cwStartMode').value==='upload'?levels():0;return n?Math.min(12,2*n):null;},
  };
  return api_;
}
