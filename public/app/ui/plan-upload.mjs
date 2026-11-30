// Project-scoped original + explicit PDF page selection. No automatic paid calls.
// A plan read from the owner's file is approved as a transcription of it.
export const TRANSCRIPTION={
  concept:'راجعت هذه النسخة وأعتمدها تخطيطيًا فقط. هذا لا يُعد اعتمادًا إنشائيًا أو تصريحًا للتنفيذ.',
  confirm:'أعتمد هذه النسخة كمخطط مقروء من ملفي (نقل مبدئي): الأبواب والنوافذ المرئية فقط مرسومة، ولم يُتحقق من الإنارة أو مسارات الوصول. هذا لا يُعد اعتمادًا إنشائيًا أو تصريحًا للتنفيذ.',
  ready:'المخطط مقروء من ملفك؛ الأبواب والنوافذ المرئية فقط مرسومة. الملاحظات الاستشارية لا تمنع اعتماده كنسخة منقولة مبدئية.',
  approved:'حُفظ اعتماد المخطط المقروء من ملفك كنسخة منقولة مبدئية. يمكنك الآن تحويلها أو تصديرها.',
  issues:{PLAN_SOURCE_TRANSCRIPTION:'مخطط مقروء من ملفك',DOOR_NOT_VISIBLE:'باب غير ظاهر في ملفك',PATH_NOT_VISIBLE:'مسار وصول غير ظاهر في ملفك',LIGHTING_NOT_DECLARED:'نقاط الإنارة لم تُحدَّد بعد',TRANSCRIPTION_ACKNOWLEDGEMENT_REQUIRED:'أكد اعتماد المخطط كنسخة مقروءة من ملفك'},
};
// Limits shared with the engine (acs_plan_sources / acs_upload_security):
// 5 MB stored file, 40 MP and 12000 px per side at most, and the vision read's
// 2576 px long side. Larger photos are downscaled here before upload.
export const LIMITS={file:5*1024*1024,image:25*1024*1024,pixels:40000000,side:12000,read:2576,preview:2*1024*1024};
const UNUSABLE='لا يمكن استخدام هذا الملف كما هو: ';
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
export function createPlanUpload(root,{storageKey,onError,onOk=()=>{},ownerText=text=>text}) {
  const $=id=>root.querySelector('#'+id),MAX=LIMITS.file;
  let floorMap=[],file=null,pdf=null,preview64=null,rows=[],selected=null,epoch=0,ready=false,uploadId=null,objectUrl=null,uploading=false,opening=false;
  function node(tag,text,parent){const n=document.createElement(tag);if(text!=null)n.textContent=text;if(parent)parent.append(n);return n;}
  const section=node('section');section.className='cw-source';section.id='cwSource';
  section.innerHTML=`<label for="cwStartMode">كيف تبدأ؟</label><select id="cwStartMode"><option value="describe">أصف مشروعي</option><option value="upload">عندي مخطط جاهز أرفعه</option></select>
  <div id="cwUploadPanel" hidden><p id="cwPlotNote" class="cw-muted">في وضع رفع المخطط ننقل مخططك كما رسمته، لذلك أخفينا قسم الأرض والارتدادات والمواقف. عرض الأرض وعمقها يبقيان للمقياس.</p><p class="cw-muted">صورة أو PDF حتى 5 ميجابايت. نصغّر الصور الكبيرة ونحذف بيانات الكاميرا والموقع على جهازك قبل الرفع.</p>
  <label for="cwPlanFile">ملف المخطط</label><input id="cwPlanFile" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/png,image/jpeg,image/webp" data-mutate>
  <div id="cwPdfPagePanel" hidden><label for="cwPdfPage">الصفحة المطلوب استخدامها</label><select id="cwPdfPage" data-mutate></select></div>
  <img id="cwSourcePreview" alt="معاينة صفحة المخطط المختارة" hidden><div id="cwNotPlan" class="cw-warning" role="alert" hidden><p>لا يبدو هذا الملف مخططًا: ألوانه كثيرة وخطوطه قليلة الاستقامة. قراءة المخطط مدفوعة، فتأكد أنه مخطط قبل المتابعة.</p><label class="cw-check"><input id="cwNotPlanConfirm" type="checkbox" data-mutate>تأكدت أن الملف مخطط وأريد حفظه وقراءته</label></div><p id="cwSourceStatus" role="status" aria-live="polite"></p>
  <button id="cwSaveSource" type="button" class="cw-primary" data-mutate disabled>حفظ المخطط في المشروع</button>
  <label for="cwSavedSource">مخطط محفوظ في هذا المشروع</label><select id="cwSavedSource" data-mutate><option value="">اختر مخططًا</option></select><button id="cwDownloadSource" type="button" disabled>تنزيل الملف الأصلي</button><button id="cwDeleteSource" type="button" data-mutate disabled>حذف الملف من المشروع</button>
  <div id="cwFloorMap" class="cw-floor-map" hidden><h3>أي مخطط لكل دور؟</h3><p class="cw-muted">أكدت أكثر من دور: اختر لكل دور صفحة أو صورة محفوظة، بدءًا من الدور الأرضي. يُقرأ كل دور مرة واحدة ضمن الطلب نفسه.</p><div id="cwFloorRows"></div><button id="cwSaveAllPages" type="button" data-mutate hidden>حفظ صفحات الملف وربطها بالأدوار بالترتيب</button></div>
  <fieldset id="cwSourceAxes" class="cw-source-axes"><legend>المقياس والاتجاه في الرسم</legend>
  <label for="cwSourceScale">كيف نضبط المقياس؟</label><select id="cwSourceScale" data-mutate><option value="">اختر طريقة</option><option value="extent">حدود الرسم هي حدود الأرض (العرض × العمق أعلاه)</option><option value="known">أعرف طول عنصر واحد في الرسم</option><option value="written">الأبعاد مكتوبة على الرسم</option></select>
  <div id="cwScaleKnown" hidden><label for="cwScaleLabel">ما العنصر؟</label><input id="cwScaleLabel" maxlength="80" autocomplete="off" placeholder="مثال: عرض المجلس" data-mutate><label for="cwScaleMeters">طوله بالمتر</label><input id="cwScaleMeters" inputmode="decimal" autocomplete="off" placeholder="مثال: 5" data-mutate></div>
  <label for="cwSourceNorth">أين الشمال في الرسم؟</label><select id="cwSourceNorth" data-mutate><option value="">اختر الاتجاه</option><option value="up">أعلى الصفحة</option><option value="down">أسفل الصفحة</option><option value="left">يسار الصفحة</option><option value="right">يمين الصفحة</option><option value="arrow">اقرأ سهم الشمال من الرسم</option></select></fieldset>
  <label for="cwSourceMode">ماذا نفعل بالمخطط؟</label><select id="cwSourceMode" data-mutate><option value="preserve">قراءة التوزيع الحالي للمراجعة</option><option value="revise">اقتراح تعديلات حسب وصفي</option><option value="complete">قراءة المخطط ثم إكمال الأبواب (تصميم كامل)</option></select>
  <p class="cw-muted">القراءة لا تضمن دقة كل العناصر؛ ستراجع المسودة بجانب الأصل قبل اعتمادها.</p></div>`;
  $('cwBriefForm').querySelector('h2').after(section);
  function notice(text){$('cwSourceStatus').textContent=text;}
  async function api(body){
    const session=await window.ACS_AUTH.freshSession();if(!session)throw new Error('انتهت جلسة الدخول. أعد الدخول قبل رفع الملف.');
    return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace/plan-source',body,session.access_token,90000);
  }
  function persist(){
    $('cwConfirmed').checked=false;
    try{localStorage.setItem(storageKey(),JSON.stringify({id:selected,floors:floorMap,mode:$('cwStartMode').value,policy:$('cwSourceMode').value,scale:$('cwSourceScale').value,north:$('cwSourceNorth').value}));}catch(e){}
  }
  function selectSource(id){selected=rows.some(r=>r.id===id)?id:null;$('cwSavedSource').value=selected||'';$('cwDownloadSource').disabled=!selected;armDelete(false);}
  // Two taps: the first asks, the second deletes. Only the member who uploaded a file can delete it.
  function armDelete(on){const b=$('cwDeleteSource');b.dataset.armed=String(on);b.textContent=on?'تأكيد حذف الملف نهائيًا':'حذف الملف من المشروع';b.disabled=!selected||uploading||opening;}
  function renderRows(){
    $('cwSavedSource').replaceChildren();const blank=node('option','اختر مخططًا',$('cwSavedSource'));blank.value='';
    for(const row of rows){const o=node('option',row.name+(row.media_type==='application/pdf'?' · الصفحة '+row.page+' من '+row.page_count:''),$('cwSavedSource'));o.value=row.id;}
    selectSource(selected);renderFloors();
  }
  function releasePreview(){if(objectUrl)URL.revokeObjectURL(objectUrl);objectUrl=null;$('cwSourcePreview').hidden=true;$('cwSourcePreview').removeAttribute('src');}
  function base64(bytes){let s='';for(let i=0;i<bytes.length;i+=32768)s+=String.fromCharCode(...bytes.subarray(i,i+32768));return btoa(s);}
  async function renderPage(){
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
    ++epoch;ready=false;uploadId=null;preview64=null;selectSource(null);persist();releasePreview();$('cwNotPlan').hidden=true;sync();
    if(pdf){await pdf.destroy();pdf=null;}$('cwPdfPagePanel').hidden=true;renderFloors();
    file=$('cwPlanFile').files[0]||null;if(!file){notice('');return;}
    if(!file.size)throw new Error('الملف فارغ. اختر ملف المخطط مرة أخرى.');
    notice('جارٍ فتح الملف…');const current=epoch;
    const magic=new Uint8Array(await file.slice(0,12).arrayBuffer());
    const isPdf=String.fromCharCode(...magic.subarray(0,5))==='%PDF-';
    if(file.size>(isPdf?MAX:LIMITS.image))throw new Error(isPdf?'اختر ملف PDF لا يتجاوز 5 ميجابايت.':'اختر صورة لا تتجاوز 25 ميجابايت؛ نصغّرها إلى 5 ميجابايت قبل الرفع.');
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
      if(!png&&!jpg&&!webp)throw new Error('الملف ليس صورة مدعومة أو PDF.');
      objectUrl=URL.createObjectURL(file);const img=$('cwSourcePreview');img.src=objectUrl;
      await img.decode();if(current!==epoch)return;
      if(img.naturalWidth*img.naturalHeight>LIMITS.pixels||Math.max(img.naturalWidth,img.naturalHeight)>LIMITS.side)throw new Error('أبعاد الصورة أكبر من 40 مليون بكسل أو 12000 بكسل للضلع. صدّر صورة أصغر.');
      img.dataset.media=png?'image/png':jpg?'image/jpeg':'image/webp';
      const before=[img.naturalWidth,img.naturalHeight];
      if(Math.max(...before)>LIMITS.read||file.size>MAX){
        file=await downscale(img,file,png);if(current!==epoch)return;
        releasePreview();objectUrl=URL.createObjectURL(file);img.src=objectUrl;await img.decode();if(current!==epoch)return;
        img.dataset.media=file.type;
      }
      img.hidden=false;ready=true;uploadId=crypto.randomUUID();flag(img);onOk();
      notice((file.size&&before[0]!==img.naturalWidth?'صغّرنا الصورة من '+before.join('×')+' إلى '+img.naturalWidth+'×'+img.naturalHeight+' بكسل على جهازك (حد قراءة المخطط). ':'')+'المعاينة جاهزة. احفظ المخطط ثم راجع المتطلبات.');sync();
    }
  }
  // Long side at most 2576 px (the vision read's limit), re-encoded from pixels:
  // no camera or GPS metadata leaves the device. A drawing stays PNG unless that
  // is still over 5 MB; a photo becomes JPEG.
  async function downscale(img,source,png){
    const scale=Math.min(1,LIMITS.read/Math.max(img.naturalWidth,img.naturalHeight));
    const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(img.naturalWidth*scale));canvas.height=Math.max(1,Math.round(img.naturalHeight*scale));
    const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0,canvas.width,canvas.height);
    const blob=(type,q)=>new Promise(r=>canvas.toBlob(r,type,q));
    try{
      let out=png?await blob('image/png'):null;
      for(const q of [.9,.82,.72,.6]){if(out&&out.size<=MAX)break;out=await blob('image/jpeg',q);}
      if(!out||out.size>MAX)throw new Error('تعذّر تصغير الصورة إلى 5 ميجابايت. صدّرها بدقة أقل ثم أعد الرفع.');
      const name=out.type==='image/jpeg'?source.name.replace(/\.(png|webp|jpe?g)$/i,'')+'.jpg':source.name;
      return new File([out],name,{type:out.type});
    }finally{canvas.width=canvas.height=0;}
  }
  function flag(source){let plan=true;try{plan=planLikeness(source).plan;}catch(e){}$('cwNotPlan').hidden=plan;$('cwNotPlanConfirm').checked=false;}
  function sync(){const blocked=uploading||opening||root.getAttribute('aria-busy')==='true'||!$('cwRecoverJob').hidden;$('cwSaveSource').disabled=blocked||!ready||(!$('cwNotPlan').hidden&&!$('cwNotPlanConfirm').checked);for(const id of ['cwStartMode','cwPlanFile','cwPdfPage','cwSavedSource','cwSourceMode','cwSourceScale','cwSourceNorth','cwScaleLabel','cwScaleMeters'])$(id).disabled=blocked;$('cwDeleteSource').disabled=blocked||!selected;}
  $('cwStartMode').addEventListener('change',()=>{$('cwUploadPanel').hidden=$('cwStartMode').value!=='upload';renderFloors();persist();});
  $('cwLevels')?.addEventListener('input',renderFloors);
  $('cwSourceMode').addEventListener('change',persist);
  $('cwNotPlanConfirm').addEventListener('change',sync);
  $('cwSourceScale').addEventListener('change',()=>{$('cwScaleKnown').hidden=$('cwSourceScale').value!=='known';persist();});
  $('cwSourceNorth').addEventListener('change',persist);
  async function prepare(fn){opening=true;sync();try{await fn();}catch(e){ready=false;releasePreview();notice(e.message);onError(e);}finally{opening=false;sync();}}
  $('cwPlanFile').addEventListener('change',()=>prepare(chooseFile));
  $('cwPdfPage').addEventListener('change',()=>{selectSource(null);persist();prepare(renderPage);});
  $('cwSavedSource').addEventListener('change',()=>{ready=false;releasePreview();selectSource($('cwSavedSource').value);persist();sync();const row=rows.find(r=>r.id===selected);notice(row?'سيستخدم الطلب '+row.name+' · الصفحة '+row.page+'. يمكنك تنزيل الأصل للمراجعة.':'اختر مخططًا محفوظًا أو ارفع ملفًا جديدًا.');});
  // Floors (U4): one saved source per floor, ground first; one read per floor.
  const FLOORS=['الدور الأرضي','الدور الأول','الدور الثاني','الدور الثالث','الدور الرابع','الدور الخامس'];
  function levels(){const n=parseInt(String($('cwLevels')?.value||'').replace(/[٠-٩]/g,d=>'٠١٢٣٤٥٦٧٨٩'.indexOf(d)),10);return Number.isFinite(n)?Math.max(1,Math.min(FLOORS.length,n)):1;}
  function renderFloors(){
    const n=levels(),map=$('cwFloorMap');map.hidden=$('cwStartMode').value!=='upload'||n<2;
    floorMap=floorMap.slice(0,n).map(id=>rows.some(r=>r.id===id)?id:null);
    $('cwFloorRows').replaceChildren();
    for(let i=0;i<n;i++){
      const label=node('label',FLOORS[i],$('cwFloorRows'));label.htmlFor='cwFloorSource'+i;
      const select=node('select',null,$('cwFloorRows'));select.id='cwFloorSource'+i;select.dataset.floor=i;select.dataset.mutate='';
      node('option','اختر صفحة أو صورة',select).value='';
      for(const row of rows){const o=node('option',label_(row),select);o.value=row.id;}
      select.value=floorMap[i]||'';select.addEventListener('change',()=>{floorMap[i]=select.value||null;persist();});
    }
    $('cwSaveAllPages').hidden=!pdf||n<2;
  }
  // The owner answers how the drawing is scaled and where north is (U5).
  function axes(){
    const kind=$('cwSourceScale').value,north=$('cwSourceNorth').value;
    if(!kind)throw new Error('اختر كيف نضبط مقياس الرسم قبل القراءة: حدود الأرض، أو طول عنصر معروف، أو الأبعاد المكتوبة.');
    if(!north)throw new Error('اختر أين الشمال في الرسم، أو اطلب قراءة سهم الشمال.');
    if(kind!=='known')return {scale:{kind},north};
    const label=$('cwScaleLabel').value.trim(),meters=Number($('cwScaleMeters').value.replace(/[٠-٩]/g,d=>'٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[٫,]/,'.'));
    if(!label||!(meters>=0.3&&meters<=200))throw new Error('اكتب اسم العنصر المعروف وطوله بالمتر (بين 0.3 و200).');
    return {scale:{kind,label,meters},north};
  }
  function label_(row){return row.name+(row.media_type==='application/pdf'?' · الصفحة '+row.page+' من '+row.page_count:'');}
  function mapFloor(id){const n=levels();if(n<2)return;if(!floorMap.includes(id)){const free=[...Array(n).keys()].find(i=>!floorMap[i]);if(free!==undefined)floorMap[free]=id;}renderFloors();persist();}
  async function saveCurrent(){
    notice('جارٍ رفع المخطط وحفظ الأصل…');
    const body={action:'upload',source_id:uploadId,name:file.name,media_type:pdf?'application/pdf':$('cwSourcePreview').dataset.media,data_base64:base64(new Uint8Array(await file.arrayBuffer())),page:pdf?Number($('cwPdfPage').value):1};
    if(pdf)body.preview_base64=preview64;
    const result=await api(body);rows=[result.source,...rows.filter(r=>r.id!==result.source.id)];selected=result.source.id;renderRows();mapFloor(selected);persist();
    return result.source;
  }
  $('cwSaveAllPages').addEventListener('click',async()=>{
    if(!pdf||uploading)return;const n=Math.min(levels(),pdf.numPages);floorMap=[];
    try{
      for(let page=1;page<=n;page++){$('cwPdfPage').value=String(page);await renderPage();uploading=true;sync();floorMap[page-1]=(await saveCurrent()).id;uploading=false;}
      renderFloors();persist();notice((n===2?'حُفظت صفحتان':'حُفظت '+n+' صفحات')+' ورُبطت بالأدوار بالترتيب. عدّل الربط أعلاه إن لزم، ثم راجع المتطلبات.');
    }catch(e){notice('توقف حفظ الصفحات. الصفحات المحفوظة تبقى في القائمة؛ أكمل الربط أو أعد المحاولة. '+(e?.message||''));onError(e);}
    finally{uploading=false;sync();}
  });
  $('cwSaveSource').addEventListener('click',async()=>{
    if(!file||!ready||$('cwSaveSource').disabled)return;ready=false;uploading=true;sync();
    try{
      await saveCurrent();notice('حُفظ الأصل في المشروع. راجع المتطلبات ثم تابع لاستخدام المخطط.');onOk();
    }catch(e){
      // A refused file stays refused: say why and that it cannot be used, not "retry".
      const refused=e?.status>=400&&e?.status<500&&['INVALID_PLAN_SOURCE','INPUT_LIMIT'].includes(e?.code);
      ready=!refused;notice(refused?(/[\u0600-\u06FF]/.test(e.message||'')&&e.message.startsWith(UNUSABLE)?e.message:UNUSABLE+(e.message||'')):'لم يتأكد حفظ الملف. أعد المحاولة؛ الرفع لا يبدأ توليدًا مدفوعًا.');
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
    if(!selected)return;try{const data=await api({action:'download',source_id:selected});const bin=atob(data.data_base64),raw=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)raw[i]=bin.charCodeAt(i);const url=URL.createObjectURL(new Blob([raw],{type:data.media_type}));const a=node('a',null,document.body);a.href=url;a.download=data.name;a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);}catch(e){onError(e);}
  });
  // U13: upload-specific wording for step 2, the paid confirmation, and the review.
  const STEP2={title:'قراءة مخططك',lead:'سنقرأ مخططك المحفوظ ونحوّله إلى مسودة تراجعها مقابل الأصل. لا يُختار هنا برنامج أو بديل.',note:'القراءة مدفوعة وتبدأ بعد تأكيدك: قراءة واحدة لكل دور، نحو 20 إلى 30 ثانية لكل قراءة.'};
  let step2Saved=null;
  function step2(uploaded){
    const card=root.querySelector('[data-step-panel="2"] .cw-card');if(!card)return;
    const h=card.querySelector('h2'),p=[...card.querySelectorAll('p')];
    step2Saved??={title:h?.textContent,lines:p.map(n=>n.textContent)};
    if(h)h.textContent=uploaded?STEP2.title:step2Saved.title;
    p.forEach((n,i)=>{n.textContent=uploaded?(i===0?STEP2.lead:i===1?STEP2.note:n.textContent):step2Saved.lines[i];});
    const go=$('cwGenerateSource');if(go)go.textContent={revise:'قراءة المخطط واقتراح التعديلات',complete:'قراءة المخطط وإكمال الأبواب'}[$('cwSourceMode').value]||'قراءة المخطط وحفظ مسودة';
  }
  function confirm(){
    const n=levels(),max=Math.min(12,2*n);
    return {title:'قراءة مخططك بالذكاء الاصطناعي؟',go:'ابدأ القراءة',sent:'جارٍ إرسال طلب قراءة المخطط وحفظ رقم المهمة…',
      text:(n>2?'سيُقرأ '+n+' أدوار: قراءة واحدة لكل دور ('+n+' قراءات). ':n===2?'سيُقرأ دوران: قراءة واحدة لكل دور (قراءتان). ':'ستُقرأ صفحة المخطط المختارة: قراءة واحدة. ')
        +'تستغرق كل قراءة عادةً من 20 إلى 30 ثانية، وتكلف نحو 5 إلى 7 سنتات من رصيد الذكاء الاصطناعي. إن لم تكتمل قراءة دور تُعاد مرة واحدة فقط، بحد أقصى '+max+' قراءات. يمكنك مغادرة الصفحة والعودة لمتابعتها.'};
  }
  // Step 3: the original beside the draft, the owner's answers, suggested changes.
  let reviewEpoch=0;const previews=new Map();
  async function review(data,level=0){
    const host=root.querySelector('.cw-drawing');if(!host)return;const current=++reviewEpoch;
    let box=$('cwSourceOriginal');const info=data?.plan_source;
    if(!info){box?.remove();$('cwSuggested')?.remove();return;}
    if(!box){box=node('figure');box.id='cwSourceOriginal';box.className='cw-original';(host.querySelector('#cwPlan')||host.firstChild).after(box);}
    const floor=info.floors.find(f=>f.level===level)||info.floors[0];
    box.replaceChildren();node('figcaption','الأصل من ملفك'+(floor?.page?' · الصفحة '+floor.page:'')+(info.north?' · الشمال: '+({up:'أعلى',down:'أسفل',left:'يسار',right:'يمين',arrow:'من سهم الرسم'}[info.north]||'')+(info.north==='arrow'&&info.north_read?' ('+({up:'أعلى',down:'أسفل',left:'يسار',right:'يمين',unknown:'لم يُقرأ'}[info.north_read]||'')+')':''):''),box);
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
  return {
    sync,step2,confirm,review,
    isRead(){return $('cwStartMode').value==='upload';},
    command(){
      if($('cwStartMode').value!=='upload')return {};
      // The plan comes first (QA 2026-11-29: with nothing saved the owner was asked
      // about the scale); then the scale and north of the saved drawing.
      const n=levels(),mode=$('cwSourceMode').value;
      if(!rows.length||n<2&&!selected)throw new Error(ready&&file?'احفظ المخطط أولًا بزر «حفظ المخطط في المشروع»، ثم تابع.':'احفظ المخطط أو اختر ملفًا محفوظًا أولًا.');
      if(n<2)return {source_id:selected,source_mode:mode,source_read:axes()};
      const floors=[...Array(n).keys()].map(i=>floorMap[i]);
      const missing=floors.findIndex(id=>!id);if(missing>=0)throw new Error('اختر مخطط '+FLOORS[missing]+' في «أي مخطط لكل دور؟» قبل المتابعة.');
      if(new Set(floors).size!==n)throw new Error('اختر صفحة مختلفة لكل دور.');
      return {source_id:floors[0],source_mode:mode,source_read:{...axes(),floors:floors.map((source_id,level)=>({source_id,level}))}};
    },
    // Read with the drawing's own dimensions (or one known length), the plot's width
    // and depth are not needed (acs_plan_sources._scale asks for them only for «extent»).
    plotOptional(){return $('cwStartMode').value==='upload'&&$('cwSourceScale').value!=='extent';},
    calls(){const n=$('cwStartMode').value==='upload'?levels():0;return n?Math.min(12,2*n):null;},
    async restore(){const data=await api({action:'list'});rows=data.sources;let saved;try{saved=JSON.parse(localStorage.getItem(storageKey())||'null');}catch(e){}selected=saved?.id;floorMap=Array.isArray(saved?.floors)?saved.floors:[];renderRows();if(saved?.mode==='upload'){$('cwStartMode').value='upload';$('cwStartMode').dispatchEvent(new Event('change'));}if(['revise','complete'].includes(saved?.policy))$('cwSourceMode').value=saved.policy;if(saved?.scale)$('cwSourceScale').value=saved.scale;$('cwScaleKnown').hidden=$('cwSourceScale').value!=='known';if(saved?.north)$('cwSourceNorth').value=saved.north;sync();},
  };
}
