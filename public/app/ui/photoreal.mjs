// «صورة واقعية بالذكاء الاصطناعي» (owner 2026-11-30): the project's 3D view as the
// owner placed it, drawn once (PNG, long side at most 1536 px) and turned into a
// photoreal image by the server through fal.ai (acs_photoreal.py), with a time of
// day: نهار / غروب / ليل. The result is a presentation image only: shown with a
// caption that cannot be closed, downloaded with that caption in the picture,
// and listed with the project's files under «صور تخيلية». It is never one of the
// engineering files and never changes the model.
//
// The viewers (approved-viewer.mjs) expose one hook on their container:
//   container.acsStill(pixelRatio, read)  draws the current camera's frame at
//   pixelRatio and hands the WebGL canvas to read() in the same task (the drawing
//   buffer is not kept), then draws the view again as it was.
// Nothing here moves the camera or touches the scene.

export const CAPTION='صورة تخيلية للعرض — المرجع هو المخططات والمجسّم';
export const LIGHTING=[['day','نهار'],['sunset','غروب'],['night','ليل']];
export const LONG_SIDE=1536;
export const MAX_BYTES=4*1024*1024;
const POLL_MS=3000,POLL_LIMIT_MS=11*60*1000,START_TIMEOUT_MS=90000,FILE_TIMEOUT_MS=60000;
const LIGHT_NAMES=Object.fromEntries(LIGHTING);
const FALLBACK='تعذّر إعداد الصورة الواقعية الآن. حاول مرة أخرى بعد قليل.';

const hasArabic=text=>/[\u0600-\u06FF]/.test(String(text||''));
const arabicNumber=n=>String(n).replace(/\d/g,d=>'٠١٢٣٤٥٦٧٨٩'[d]);
function el(tag,text,parent,cls){const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;if(parent)parent.append(n);return n;}

// The still's size: the canvas's shape, its long side LONG_SIDE (never larger),
// and the pixel ratio to draw it at from the canvas's CSS size.
export function stillSize(cssWidth,cssHeight,longSide=LONG_SIDE){
  const w=Math.max(1,Number(cssWidth)||0),h=Math.max(1,Number(cssHeight)||0),ratio=longSide/Math.max(w,h);
  return {ratio,width:Math.max(1,Math.min(longSide,Math.floor(w*ratio))),height:Math.max(1,Math.min(longSide,Math.floor(h*ratio)))};
}

// The server's Arabic message, or a plain one: never an English or technical text.
export function ownerError(error){
  const message=error?.message;
  return typeof message==='string'&&message.length<=400&&hasArabic(message)?message:FALLBACK;
}

export function bytesToBase64(bytes){
  if(typeof bytes.toBase64==='function')return bytes.toBase64();
  let binary='';for(let i=0;i<bytes.length;i+=0x8000)binary+=String.fromCharCode(...bytes.subarray(i,i+0x8000));
  return btoa(binary);
}
function base64ToBytes(text){
  if(typeof Uint8Array.fromBase64==='function')return Uint8Array.fromBase64(text);
  const binary=atob(text),out=new Uint8Array(binary.length);for(let i=0;i<binary.length;i++)out[i]=binary.charCodeAt(i);return out;
}

// One PNG of the view as it is now. A still over MAX_BYTES (a busy scene) is
// drawn again smaller; the server checks the same limits.
export async function captureStill(container,longSide=LONG_SIDE){
  const still=container?.acsStill,canvas=container?.querySelector?.('canvas');
  if(typeof still!=='function'||!canvas)throw new Error('افتح المجسّم ثلاثي الأبعاد أولًا ثم اضغط الزر.');
  for(const side of [longSide,1280,1024]){
    const size=stillSize(canvas.clientWidth,canvas.clientHeight,side);
    const copy=document.createElement('canvas');copy.width=size.width;copy.height=size.height;
    const drawn=still(size.ratio,source=>{const ctx=copy.getContext('2d');ctx.drawImage(source,0,0,size.width,size.height);return true;});
    if(drawn!==true)throw new Error('تعذّر التقاط العرض على هذا الجهاز. أعد فتح المجسّم ثم حاول مرة أخرى.');
    const blob=await new Promise(resolve=>copy.toBlob(resolve,'image/png'));
    if(!blob)throw new Error('تعذّر التقاط العرض على هذا الجهاز. أعد فتح المجسّم ثم حاول مرة أخرى.');
    if(blob.size<=MAX_BYTES)return {blob,width:size.width,height:size.height};
  }
  throw new Error('لقطة العرض أكبر من الحد المسموح (٤ ميغابايت). صغّر نافذة العرض ثم حاول مرة أخرى.');
}

// /v1/projects/<id>/workspace/photoreal with the signed-in session.
function client(projectId){
  return async(body,timeout=20000)=>{
    const id=projectId();if(!id)throw new Error('افتح مشروعك أولًا.');
    const session=await window.ACS_AUTH.freshSession();
    if(!session)throw Object.assign(new Error('انتهت جلسة الدخول. أعد تحميل الصفحة لتسجيل الدخول؛ نسخك محفوظة.'),{code:'AUTH_REQUIRED'});
    return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+id+'/workspace/photoreal',body,session.access_token,timeout);
  };
}

function renderDate(value){
  const at=new Date(value);if(Number.isNaN(at.getTime()))return '';
  try{return at.toLocaleString('ar',{day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'});}catch(e){return at.toISOString().slice(0,16).replace('T',' ');}
}
const renderLabel=render=>'صورة تخيلية · '+(LIGHT_NAMES[render?.lighting]||'')+(render?.created_at?' · '+renderDate(render.created_at):'');

// The download keeps the caption in the picture: a band under the image.
async function captioned(blob){
  const bitmap=await createImageBitmap(blob);
  const band=Math.max(40,Math.round(bitmap.width*.045)),canvas=document.createElement('canvas');
  canvas.width=bitmap.width;canvas.height=bitmap.height+band;
  const ctx=canvas.getContext('2d');ctx.drawImage(bitmap,0,0);bitmap.close?.();
  ctx.fillStyle='#14231d';ctx.fillRect(0,bitmap.height,canvas.width,band);
  ctx.fillStyle='#ffffff';ctx.font='600 '+Math.round(band*.42)+'px system-ui,"Segoe UI",Tahoma,sans-serif';
  ctx.direction='rtl';ctx.textAlign='center';ctx.textBaseline='middle';
  ctx.fillText(CAPTION,canvas.width/2,bitmap.height+band/2,canvas.width-24);
  const out=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
  if(!out)throw new Error('caption');
  return out;
}
// Inside the open dialog: the page behind a modal dialog is inert, and a link
// there loses its file name.
function saveBlob(blob,name,parent){
  const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;parent.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}

// The image with its caption, in a dialog (the page's own .cw-dialog).
let openDialog=null;
export async function showRender(request,render){
  const data=await request({action:'file',render_id:render.id},FILE_TIMEOUT_MS);
  const bytes=base64ToBytes(data.data_base64),type=typeof data.media_type==='string'?data.media_type:'image/png';
  const blob=new Blob([bytes],{type}),url=URL.createObjectURL(blob);
  openDialog?.close?.();
  const holder=document.getElementById('designWorkspace')||document.body;
  const dialog=el('dialog',null,holder,'cw-dialog pr-dialog');dialog.setAttribute('aria-labelledby','prDialogTitle');
  el('h2','صورة تخيلية بالذكاء الاصطناعي',dialog).id='prDialogTitle';
  const figure=el('figure',null,dialog,'pr-figure');
  const img=el('img',null,figure);img.src=url;img.alt='صورة تخيلية واقعية للمبنى من زاوية العرض المختارة، '+(LIGHT_NAMES[render.lighting]||'');
  el('figcaption',CAPTION,figure,'pr-caption');
  el('p','أُعدّت بالذكاء الاصطناعي من لقطة المجسّم للعرض فقط؛ قد تختلف فيها تفاصيل عن التصميم. ليست من ملفات التسليم الهندسية.',dialog,'cw-muted pr-note');
  const actions=el('div',null,dialog,'cw-actions');
  const save=el('button','تنزيل الصورة',actions,'cw-primary');save.type='button';
  const close=el('button','إغلاق',actions);close.type='button';
  const name='صورة-تخيلية-'+(LIGHT_NAMES[render.lighting]||'')+'-'+String(render.created_at||'').slice(0,10)+'.png';
  save.addEventListener('click',async()=>{save.disabled=true;try{saveBlob(await captioned(blob),name,dialog);}catch(e){saveBlob(blob,name,dialog);}finally{save.disabled=false;}});
  const done=()=>{URL.revokeObjectURL(url);dialog.remove();if(openDialog===dialog)openDialog=null;};
  close.addEventListener('click',()=>dialog.close());dialog.addEventListener('close',done,{once:true});
  openDialog=dialog;
  if(typeof dialog.showModal==='function')dialog.showModal();else dialog.setAttribute('open','');
  close.focus({preventScroll:true});
  return dialog;
}

// One render followed per project, whichever bar or list asked: a 3D view closed
// and opened again shows the same render still being prepared.
const following=new Map();
function follow(projectKey,request,render,onChange){
  if(following.has(projectKey))return following.get(projectKey);
  const started=Date.now();
  const promise=(async()=>{
    let current=render;
    while(current?.state==='RUNNING'&&Date.now()-started<POLL_LIMIT_MS){
      await new Promise(resolve=>setTimeout(resolve,POLL_MS));
      try{current=(await request({action:'status',render_id:render.id})).render||current;}
      catch(e){if(e?.code==='PHOTOREAL_NOT_FOUND')return {...render,state:'FAILED',error_message:ownerError(e)};}
      onChange?.(current);
    }
    return current?.state==='RUNNING'?{...current,state:'FAILED',error_message:'استغرقت الصورة وقتًا أطول من المعتاد. ستظهر في «صور تخيلية» إن اكتملت.'}:current;
  })();
  following.set(projectKey,promise);
  promise.finally(()=>{if(following.get(projectKey)===promise)following.delete(projectKey);});
  return promise;
}

// «صور تخيلية»: the project's renders, listed apart from the engineering files.
export function createRenderGallery(panel,{projectId,request=client(projectId)}={}){
  const section=el('section',null,panel,'cw-renders');section.id='cwRenders';section.hidden=true;section.setAttribute('aria-labelledby','cwRendersTitle');
  el('h3','صور تخيلية',section).id='cwRendersTitle';
  el('p','صور للعرض أُعدّت بالذكاء الاصطناعي من لقطات المجسّم. ليست من ملفات التسليم الهندسية؛ المرجع هو المخططات والمجسّم.',section,'cw-muted');
  const list=el('div',null,section,'cw-actions pr-list');list.setAttribute('role','group');list.setAttribute('aria-label','صور تخيلية');
  let config=null,epoch=0,watching=null;
  const gallery={section,request,
    config:()=>config,
    async refresh(){
      const mine=++epoch;let data;
      try{data=await request({action:'list'});}catch(e){return config;}
      if(mine!==epoch)return config;
      config=data;list.replaceChildren();
      const renders=(data.renders||[]).filter(r=>r.state==='SUCCEEDED'||r.state==='RUNNING');
      for(const render of renders){
        if(render.state==='RUNNING'){el('p',renderLabel(render)+' · قيد الإعداد…',list,'cw-muted pr-running');continue;}
        const b=el('button',renderLabel(render),list);b.type='button';b.dataset.render=render.id;
        b.addEventListener('click',async()=>{b.disabled=true;try{await showRender(request,render);}catch(e){gallery.onError?.(ownerError(e));}finally{b.disabled=false;}});
      }
      section.hidden=!renders.length;
      const running=(data.renders||[]).find(r=>r.state==='RUNNING');
      if(running&&watching!==running.id){watching=running.id;follow(projectId(),request,running).then(()=>{watching=null;gallery.refresh();});}
      gallery.onConfig?.(data);
      return data;
    }};
  return gallery;
}

// The button in a 3D view: the time of day, the button, and one line saying what
// happens and what is left today.
export function attachPhotoreal(host,{projectId,revisionId=null,source='approved',gallery=null,request=gallery?.request||client(projectId)}={}){
  if(!host||typeof host.acsStill!=='function')return null;
  host.querySelector(':scope > .pr-bar')?.remove();
  const bar=el('div',null,host,'pr-bar');bar.setAttribute('role','group');bar.setAttribute('aria-labelledby','prTitle');
  el('strong','صورة واقعية بالذكاء الاصطناعي',bar,'pr-title').id='prTitle';
  const lights=el('div',null,bar,'pr-lights');lights.setAttribute('role','radiogroup');lights.setAttribute('aria-label','الإضاءة');
  let lighting='day';
  const choices=LIGHTING.map(([value,label])=>{
    const b=el('button',label,lights);b.type='button';b.dataset.lighting=value;b.setAttribute('role','radio');
    b.addEventListener('click',()=>{lighting=value;sync();});return b;});
  lights.addEventListener('keydown',event=>{
    const step={ArrowLeft:1,ArrowDown:1,ArrowRight:-1,ArrowUp:-1}[event.key];if(!step)return;   // right to left
    event.preventDefault();const at=LIGHTING.findIndex(([value])=>value===lighting),next=choices[(at+step+choices.length)%choices.length];
    lighting=next.dataset.lighting;sync();next.focus();});
  const go=el('button','صورة واقعية بالذكاء الاصطناعي',bar,'cw-primary pr-go');go.type='button';
  const note=el('p','',bar,'pr-note');note.setAttribute('role','status');note.setAttribute('aria-live','polite');
  const say=(text,bad=false)=>{note.textContent=text;note.classList.toggle('bad',bad);note.setAttribute('role',bad?'alert':'status');};
  let enabled=null,working=false,remaining=null,unlimited=false;
  function sync(){
    for(const b of choices){const on=b.dataset.lighting===lighting;b.setAttribute('aria-checked',String(on));b.tabIndex=on?0:-1;}
    go.disabled=working||enabled===false||remaining===0;
    lights.querySelectorAll('button').forEach(b=>{b.disabled=working||enabled===false;});
  }
  function idle(){
    if(enabled===false){say('الخدمة غير مفعّلة بعد.');return;}
    const left=unlimited||remaining==null?'':remaining===0?' استخدمت صورك الخمس اليوم؛ تتاح صورة جديدة بعد ٢٤ ساعة من أقدمها.':' متبقٍّ لك اليوم: '+arabicNumber(remaining)+' من ٥.';
    say('تُرسل لقطة هذا العرض كما تراه إلى خدمة fal.ai لتصير صورة واقعية للعرض فقط.'+left,remaining===0&&!unlimited);
  }
  function apply(data){enabled=data.enabled===true;unlimited=data.unlimited===true;remaining=Number.isInteger(data.remaining)?data.remaining:null;sync();}
  function configure(data){
    if(!data||!bar.isConnected)return;
    apply(data);
    const running=(data.renders||[]).find(r=>r.state==='RUNNING');
    if(running&&!working)watch(running);else if(!working)idle();
  }
  // A later list (after a render) brings the account's renders left today.
  if(gallery)gallery.onConfig=data=>{if(data&&bar.isConnected)apply(data);};
  async function watch(render){
    working=true;sync();say('جارٍ إعداد الصورة الواقعية… تستغرق عادةً أقل من دقيقة، ويمكنك متابعة العمل.');
    const done=await follow(projectId(),request,render);
    working=false;
    if(done?.state==='SUCCEEDED'){
      if(remaining!=null&&!unlimited&&render.fresh)remaining=Math.max(0,remaining-1);
      idle();say('اكتملت الصورة الواقعية. تجدها أيضًا في «صور تخيلية».');
      if(bar.isConnected)try{await showRender(request,done);}catch(e){say(ownerError(e),true);}
    }else say(done?.error_message&&hasArabic(done.error_message)?done.error_message:FALLBACK,true);
    sync();gallery?.refresh();
  }
  go.addEventListener('click',async()=>{
    if(working||enabled===false)return;
    working=true;sync();say('جارٍ التقاط العرض…');
    try{
      const shot=await captureStill(host);
      say('جارٍ إرسال اللقطة…');
      const capture=bytesToBase64(new Uint8Array(await shot.blob.arrayBuffer()));
      const id=globalThis.crypto?.randomUUID?.();if(!id)throw new Error('هذا المتصفح لا يدعم الميزة. حدّثه ثم حاول مرة أخرى.');
      const data=await request({action:'start',render_id:id,lighting,view_source:source,revision_id:revisionId||null,capture_base64:capture},START_TIMEOUT_MS);
      working=false;
      await watch({...data.render,fresh:true});
    }catch(e){
      working=false;sync();say(ownerError(e),true);
      if(['PHOTOREAL_NOT_CONFIGURED'].includes(e?.code)){enabled=false;sync();}
      if(e?.code==='PHOTOREAL_ACCOUNT_DAILY_LIMIT'){remaining=0;sync();}
    }
  });
  sync();
  const known=gallery?.config?.();
  if(known)configure(known);
  else{say('جارٍ التحقق من الخدمة…');(gallery?gallery.refresh():request({action:'list'})).then(data=>{if(data)configure(data);else{idle();sync();}}).catch(()=>{idle();sync();});}
  return {bar,inspect:()=>({lighting,enabled,remaining,unlimited,working,note:note.textContent,disabled:go.disabled})};
}
