// «صورة واقعية بالذكاء الاصطناعي» (owner 2026-11-30): the project's 3D view as the
// owner placed it, drawn once (PNG, long side at most 1536 px) and turned into a
// photoreal image by the server through fal.ai (acs_photoreal.py), with a time of
// day: نهار / غروب / ليل. The result is a presentation image only: shown with a
// caption that cannot be closed, downloaded with that caption in the picture,
// and listed with the project's files under «صور تخيلية». It is never one of the
// engineering files and never changes the model.
//
// Two more, the same way (owner 2026-11-30):
//   «ألبوم صور واقعية (6 صور)»  the viewer sets six views itself (ui/album-views.mjs),
//     draws each and puts the camera back; the six are sent one by one as one
//     album and shown as a gallery to swipe, each with the caption, each
//     downloadable, and «تنزيل الكل».
//   «جولة فيديو (5 ثوانٍ)»  a short clip (or 10 s) made from a finished still of the
//     project, optionally from the front to the pool of an album; played inline,
//     muted, with the caption, and downloadable. Without a still, one is made
//     first from the current view, and the owner is told so with its cost.
// Each shows its cost before it starts.
//
// The viewers (approved-viewer.mjs) expose two hooks on their container:
//   container.acsStill(pixelRatio, read)  draws the current camera's frame at
//   pixelRatio and hands the WebGL canvas to read() in the same task (the drawing
//   buffer is not kept), then draws the view again as it was.
//   container.acsViews  {list(), still(name, pixelRatio, read)}: the album's views,
//   each set, drawn and the camera put back in the same task.
//
// The model a still is drawn from (live 2026-11-30): the designer's model shows the
// windows as flat blue patches and no doors, the approved ACS model wooden doors
// and framed windows. For an approved version with both models the workspace gives
// `switchSource` and the approved model is the default; «الالتقاط من» keeps the
// owner's own choice. A capture asked in the other model's view opens that model
// first: the album goes on there by itself (it sets its own views), a single image
// waits for the owner to place the camera (the still is the view as he sees it).

import {asciiFileName} from './file-names.mjs';

export const CAPTION='صورة تخيلية للعرض — المرجع هو المخططات والمجسّم';
export const LIGHTING=[['day','نهار'],['sunset','غروب'],['night','ليل']];
export const LONG_SIDE=1536;
export const MAX_BYTES=4*1024*1024;
export const ALBUM_LABEL='ألبوم صور واقعية (6 صور)';
export const videoLabel=seconds=>'جولة فيديو ('+seconds+' ثوانٍ)';
export const VIEW_NAMES={front:'الواجهة الأمامية',rear:'الجهة الخلفية والحديقة',pool:'المسبح والفناء',aerial:'منظر جوي',living:'الصالة والمجلس',entrance:'المدخل من الشارع'};
// The third view is named from what the model has (live 2026-11-30: a villa without
// a pool showed «المسبح والفناء» on the slide, in the alt text, the video's list and
// the file name while the confirmation said «الفناء الجانبي»): «المسبح والفناء» with
// a pool, else «الفناء الجانبي», as ui/album-views.mjs frames it. The server keeps the
// view's name «pool» either way. `pool`: true or false from the model, or null when
// the page does not know it (an album of another version keeps «المسبح والفناء»).
export const NO_POOL='الفناء الجانبي';
export const viewLabel=(view,pool=null)=>view==='pool'&&pool===false?NO_POOL:VIEW_NAMES[view]||'';
// What the server answers before its list arrives (acs_photoreal.prices()).
const DEFAULT_PRICES={image:.08,album:.48,video:{5:.35,10:.7}};
const POLL_MS=3000,POLL_LIMIT_MS=11*60*1000,ALBUM_LIMIT_MS=22*60*1000,START_TIMEOUT_MS=90000,FILE_TIMEOUT_MS=60000,VIDEO_FILE_TIMEOUT_MS=120000;
const LIGHT_NAMES=Object.fromEntries(LIGHTING);
const FALLBACK='تعذّر إعداد الصورة الواقعية الآن. حاول مرة أخرى بعد قليل.';
// Refusals after which the album's other views are not sent.
const ALBUM_STOP=new Set(['PHOTOREAL_PAUSED','PHOTOREAL_PROVIDER_KEY','PHOTOREAL_PROVIDER_CREDIT','PHOTOREAL_ALBUM_CLOSED','PHOTOREAL_NOT_CONFIGURED','PHOTOREAL_IN_PROGRESS','AUTH_REQUIRED']);

const hasArabic=text=>/[؀-ۿ]/.test(String(text||''));
const arabicNumber=n=>String(n).replace(/\d/g,d=>'٠١٢٣٤٥٦٧٨٩'[d]);
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function el(tag,text,parent,cls){const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;if(parent)parent.append(n);return n;}
const newId=()=>{const id=globalThis.crypto?.randomUUID?.();if(!id)throw new Error('هذا المتصفح لا يدعم الميزة. حدّثه ثم حاول مرة أخرى.');return id;};

// A price in US dollars, in Arabic digits: «٠٫٤٨ دولار».
export function money(usd){const n=Number(usd);return Number.isFinite(n)?arabicNumber(n.toFixed(2)).replace('.','٫')+' دولار':'';}

// The still's size: the canvas's shape, its long side LONG_SIDE (never larger),
// and the pixel ratio to draw it at from the canvas's CSS size.
export function stillSize(cssWidth,cssHeight,longSide=LONG_SIDE){
  const w=Math.max(1,Number(cssWidth)||0),h=Math.max(1,Number(cssHeight)||0),ratio=longSide/Math.max(w,h);
  return {ratio,width:Math.max(1,Math.min(longSide,Math.floor(w*ratio))),height:Math.max(1,Math.min(longSide,Math.floor(h*ratio)))};
}

// The server's Arabic message, or a plain one: never an English or technical text.
export function ownerError(error,fallback=FALLBACK){
  const message=error?.message;
  return typeof message==='string'&&message.length<=400&&hasArabic(message)?message:fallback;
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

// One PNG of the view as it is now, or of one of the album's views (`view`). A
// still over MAX_BYTES (a busy scene) is drawn again smaller; the server checks
// the same limits.
export async function captureStill(container,longSide=LONG_SIDE,view=null){
  const still=view?(ratio,read)=>container?.acsViews?.still?.(view,ratio,read):container?.acsStill,canvas=container?.querySelector?.('canvas');
  if(typeof still!=='function'||!canvas||(view&&typeof container?.acsViews?.still!=='function'))throw new Error('افتح المجسّم ثلاثي الأبعاد أولًا ثم اضغط الزر.');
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
const when=render=>render?.created_at?' · '+renderDate(render.created_at):'';
const renderLabel=render=>'صورة تخيلية · '+(LIGHT_NAMES[render?.lighting]||'')+when(render);
const albumLabel=album=>'ألبوم صور واقعية · '+(LIGHT_NAMES[album?.lighting]||'')+when(album);
const videoName=render=>'جولة فيديو · '+arabicNumber(render?.duration_s||5)+' ثوانٍ'+when(render);
const stillLabel=(render,pool=null)=>render?.kind==='album_item'?'ألبوم · '+viewLabel(render.view_name,pool)+' · '+(LIGHT_NAMES[render.lighting]||''):renderLabel(render);
// How many images, in Arabic: «١ صورة»، «صورتان»، «٣ صور» … «١٠ صور»، «١١ صورة»
// (live 2026-11-30: «(١ صور)»).
export function photoCount(n){
  const count=Math.max(0,Math.trunc(Number(n)||0)),tail=count%100;
  return count===2?'صورتان':arabicNumber(count)+(tail>=3&&tail<=10?' صور':' صورة');
}

// The saved file's name (live 2026-11-30: every image and the video came out as
// «download», and «تنزيل الكل» wrote six files over one another; ui/file-names.mjs):
// ASCII, with «AI-render» so a shared file still says what it is (a video carries no
// caption band), the project, what it shows and when (UTC); one name per file.
//   ACS-4da55472-AI-render-image-sunset-2026-11-30-1931.png
//   ACS-4da55472-AI-render-album-03-court-day-2026-11-30-2125.png
//   ACS-4da55472-AI-render-video-5s-2026-11-30-2129.mp4
export function renderFileName(render,project='',pool=null){
  const id=String(project||'').replace(/[^A-Za-z0-9]/g,'').slice(0,8)||'project';
  const at=new Date(render?.created_at),stamp=Number.isNaN(at.getTime())?'':at.toISOString().slice(0,16).replace('T','-').replace(':','');
  const light=Object.hasOwn(LIGHT_NAMES,String(render?.lighting))?render.lighting:'';
  const what=render?.kind==='video'?['video',(Number(render.duration_s)||5)+'s']
    :render?.kind==='album_item'?['album',String((Number(render.album_index)||0)+1).padStart(2,'0'),
      render.view_name==='pool'&&pool===false?'court':Object.hasOwn(VIEW_NAMES,String(render.view_name))?render.view_name:'view',light]
    :['image',light];
  return asciiFileName(['ACS',id,'AI-render',...what,stamp].filter(Boolean).join('-')+(render?.kind==='video'?'.mp4':'.png'),'ACS-AI-render');
}

// The download keeps the caption in the picture: a band under the image. The
// bitmap's size is read before anything else and the bitmap closed last: a
// closed ImageBitmap reports 0 x 0, which put the band over the top of the image
// and left a transparent strip at the bottom (live bug, 2026-11-30).
export async function captioned(blob){
  const bitmap=await createImageBitmap(blob),width=bitmap.width,height=bitmap.height;
  const band=Math.max(40,Math.round(width*.045)),canvas=document.createElement('canvas');
  canvas.width=width;canvas.height=height+band;
  const ctx=canvas.getContext('2d');ctx.drawImage(bitmap,0,0);
  ctx.fillStyle='#14231d';ctx.fillRect(0,height,width,band);
  ctx.fillStyle='#ffffff';ctx.font='600 '+Math.round(band*.42)+'px system-ui,"Segoe UI",Tahoma,sans-serif';
  ctx.direction='rtl';ctx.textAlign='center';ctx.textBaseline='middle';
  ctx.fillText(CAPTION,width/2,height+band/2,width-24);
  bitmap.close?.();
  const out=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
  if(!out)throw new Error('caption');
  return out;
}
// Inside the open dialog: the page behind a modal dialog is inert, and a link
// there loses its file name. The name is ASCII (ui/file-names.mjs).
function saveBlob(blob,name,parent){
  const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=asciiFileName(name,'ACS-AI-render');parent.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}
async function fetchFile(request,render,timeout=FILE_TIMEOUT_MS){
  const data=await request({action:'file',render_id:render.id},timeout);
  const type=typeof data.media_type==='string'?data.media_type:'image/png';
  return new Blob([base64ToBytes(data.data_base64)],{type});
}

// A dialog of the page (its own .cw-dialog), one at a time.
let openDialog=null;
function newDialog(title,cls){
  openDialog?.close?.();
  const holder=document.getElementById('designWorkspace')||document.body;
  const dialog=el('dialog',null,holder,'cw-dialog pr-dialog'+(cls?' '+cls:''));dialog.setAttribute('aria-labelledby','prDialogTitle');
  el('h2',title,dialog).id='prDialogTitle';
  return dialog;
}
function openModal(dialog,focus,cleanup){
  dialog.addEventListener('close',()=>{cleanup?.();dialog.remove();if(openDialog===dialog)openDialog=null;},{once:true});
  openDialog=dialog;
  if(typeof dialog.showModal==='function')dialog.showModal();else dialog.setAttribute('open','');
  focus?.focus({preventScroll:true});
  return dialog;
}
const NOTE='أُعدّت بالذكاء الاصطناعي من لقطة المجسّم للعرض فقط؛ قد تختلف فيها تفاصيل عن التصميم. ليست من ملفات التسليم الهندسية.';

// The image with its caption, in a dialog.
export async function showRender(request,render,{project=''}={}){
  const blob=await fetchFile(request,render),url=URL.createObjectURL(blob);
  const dialog=newDialog('صورة تخيلية بالذكاء الاصطناعي');
  const figure=el('figure',null,dialog,'pr-figure');
  const img=el('img',null,figure);img.src=url;img.alt='صورة تخيلية واقعية للمبنى من زاوية العرض المختارة، '+(LIGHT_NAMES[render.lighting]||'');
  el('figcaption',CAPTION,figure,'pr-caption');
  el('p',NOTE,dialog,'cw-muted pr-note');
  const actions=el('div',null,dialog,'cw-actions');
  const save=el('button','تنزيل الصورة',actions,'cw-primary');save.type='button';
  const close=el('button','إغلاق',actions);close.type='button';
  const name=renderFileName(render,project);
  save.addEventListener('click',async()=>{save.disabled=true;try{saveBlob(await captioned(blob),name,dialog);}catch(e){saveBlob(blob,name,dialog);}finally{save.disabled=false;}});
  close.addEventListener('click',()=>dialog.close());
  return openModal(dialog,close,()=>URL.revokeObjectURL(url));
}

// «ألبوم صور واقعية»: the six views side by side, swiped one at a time (scroll
// snap; «السابق» / «التالي» and the arrow keys too), each with the caption and
// its own download, and «تنزيل الكل» one file after another. pool: what the
// album's model has (viewLabel), project: for the file names.
export async function showAlbum(request,album,{project='',pool=null}={}){
  const items=(album.items||[]).slice().sort((a,b)=>(a.album_index||0)-(b.album_index||0));
  const dialog=newDialog('ألبوم صور واقعية','pr-album');
  const strip=el('div',null,dialog,'pr-strip');strip.tabIndex=0;strip.setAttribute('role','group');
  strip.setAttribute('aria-roledescription','معرض');strip.setAttribute('aria-label','صور الألبوم؛ اسحب للتنقل بينها');
  const total=items.length;
  const slides=items.map((item,index)=>{
    const figure=el('figure',null,strip,'pr-figure pr-slide');figure.dataset.index=String(index);figure.dataset.view=item.view_name||'';
    figure.setAttribute('role','group');figure.setAttribute('aria-roledescription','صورة');
    figure.setAttribute('aria-label',viewLabel(item.view_name,pool)+'، '+arabicNumber(index+1)+' من '+arabicNumber(total));
    const frame=el('div',null,figure,'pr-frame');
    const wait=el('p',item.state==='SUCCEEDED'?'جارٍ تحميل الصورة…':item.state==='RUNNING'?'قيد الإعداد…':(hasArabic(item.error_message)?item.error_message:'تعذّرت هذه الزاوية.'),frame,'pr-wait');
    el('figcaption',CAPTION,figure,'pr-caption');
    const foot=el('div',null,figure,'pr-slide-foot');
    el('span',viewLabel(item.view_name,pool)+' · '+arabicNumber(index+1)+' من '+arabicNumber(total),foot,'pr-slide-name');
    const save=el('button','تنزيل هذه الصورة',foot,'pr-save');save.type='button';save.disabled=true;
    const slide={item,figure,frame,wait,save,blob:null,url:null,name:renderFileName(item,project,pool)};
    save.addEventListener('click',async()=>{if(!slide.blob)return;save.disabled=true;try{saveBlob(await captioned(slide.blob),slide.name,dialog);}catch(e){saveBlob(slide.blob,slide.name,dialog);}finally{save.disabled=false;}});
    return slide;
  });
  const nav=el('div',null,dialog,'pr-nav');
  const prev=el('button','السابق',nav,'pr-prev');prev.type='button';
  const count=el('span','',nav,'pr-count');count.setAttribute('aria-live','polite');
  const next=el('button','التالي',nav,'pr-next');next.type='button';
  el('p',NOTE,dialog,'cw-muted pr-note');
  const actions=el('div',null,dialog,'cw-actions');
  const all=el('button','تنزيل الكل',actions,'cw-primary pr-save-all');all.type='button';all.disabled=true;
  const close=el('button','إغلاق',actions);close.type='button';
  let current=0;
  const sync=()=>{count.textContent=arabicNumber(current+1)+' / '+arabicNumber(total);prev.disabled=current<=0;next.disabled=current>=total-1;};
  // The slide nearest the strip's centre (right to left or not).
  const nearest=()=>{const box=strip.getBoundingClientRect(),middle=(box.left+box.right)/2;let best=0,gap=Infinity;
    slides.forEach((s,i)=>{const r=s.figure.getBoundingClientRect(),d=Math.abs((r.left+r.right)/2-middle);if(d<gap){gap=d;best=i;}});return best;};
  const go=index=>{current=Math.max(0,Math.min(total-1,index));slides[current]?.figure.scrollIntoView({block:'nearest',inline:'center'});sync();};
  strip.addEventListener('scroll',()=>{const at=nearest();if(at!==current){current=at;sync();}},{passive:true});
  prev.addEventListener('click',()=>go(current-1));next.addEventListener('click',()=>go(current+1));
  strip.addEventListener('keydown',event=>{const step={ArrowLeft:1,ArrowRight:-1}[event.key];if(!step)return;event.preventDefault();go(current+step);});   // right to left
  all.addEventListener('click',async()=>{
    all.disabled=true;
    try{for(const slide of slides.filter(s=>s.blob)){let file;try{file=await captioned(slide.blob);}catch(e){file=slide.blob;}saveBlob(file,slide.name,dialog);await sleep(450);}}
    finally{all.disabled=!slides.some(s=>s.blob);}
  });
  close.addEventListener('click',()=>dialog.close());
  let closed=false;
  openModal(dialog,close,()=>{closed=true;for(const s of slides)if(s.url)URL.revokeObjectURL(s.url);});
  sync();
  dialog.acsAlbum={current:()=>current,loaded:()=>slides.filter(s=>s.blob).length,total};
  // The images, one after another.
  for(const slide of slides){
    if(closed)break;if(slide.item.state!=='SUCCEEDED')continue;
    try{
      slide.blob=await fetchFile(request,slide.item);if(closed)break;
      slide.url=URL.createObjectURL(slide.blob);
      const img=el('img',null,null);img.alt='صورة تخيلية واقعية للمبنى: '+viewLabel(slide.item.view_name,pool)+'، '+(LIGHT_NAMES[slide.item.lighting]||'');img.src=slide.url;
      slide.wait.replaceWith(img);slide.save.disabled=false;all.disabled=false;
    }catch(e){slide.wait.textContent=ownerError(e);}
  }
  return dialog;
}

// «جولة فيديو»: the clip, played inline and muted, with the caption.
export async function showVideo(request,render,{project=''}={}){
  const blob=await fetchFile(request,render,VIDEO_FILE_TIMEOUT_MS),url=URL.createObjectURL(blob.type==='video/mp4'?blob:new Blob([blob],{type:'video/mp4'}));
  const dialog=newDialog('جولة فيديو بالذكاء الاصطناعي','pr-video-dialog');
  const figure=el('figure',null,dialog,'pr-figure');
  const video=el('video',null,figure,'pr-video');
  video.muted=true;video.defaultMuted=true;video.playsInline=true;video.controls=true;video.loop=true;video.preload='auto';
  video.setAttribute('muted','');video.setAttribute('playsinline','');video.setAttribute('aria-label','جولة فيديو تخيلية حول المبنى، '+arabicNumber(render.duration_s||5)+' ثوانٍ');
  video.src=url;
  el('figcaption',CAPTION,figure,'pr-caption');
  // The clip carries no caption band (it is not re-encoded): its file name says AI-render.
  el('p','أُعدّت بالذكاء الاصطناعي من صورة تخيلية للعرض فقط؛ قد تختلف فيها تفاصيل عن التصميم. ليست من ملفات التسليم الهندسية. الفيديو المنزَّل بلا شريط «صورة تخيلية»، واسم ملفه فيه AI-render ليبقى واضحًا أنه تخيلي إن شاركته.',dialog,'cw-muted pr-note');
  const actions=el('div',null,dialog,'cw-actions');
  const save=el('button','تنزيل الفيديو',actions,'cw-primary');save.type='button';
  const close=el('button','إغلاق',actions);close.type='button';
  save.addEventListener('click',()=>saveBlob(blob,renderFileName(render,project),dialog));
  close.addEventListener('click',()=>dialog.close());
  openModal(dialog,close,()=>{video.pause();video.removeAttribute('src');video.load?.();URL.revokeObjectURL(url);});
  video.play?.()?.catch?.(()=>{});
  return dialog;
}

// One job followed per project, whichever bar or list asked: a 3D view closed
// and opened again shows the same render, album or video still being prepared.
const following=new Map();
function follow(projectKey,request,render,onChange,limit=POLL_LIMIT_MS){
  if(following.has(projectKey))return following.get(projectKey);
  const started=Date.now();
  const promise=(async()=>{
    let current=render;
    while(current?.state==='RUNNING'&&Date.now()-started<limit){
      await sleep(POLL_MS);
      try{current=(await request({action:'status',render_id:render.id})).render||current;}
      catch(e){if(e?.code==='PHOTOREAL_NOT_FOUND')return {...render,state:'FAILED',error_message:ownerError(e)};}
      onChange?.(current);
    }
    return current?.state==='RUNNING'?{...current,state:'FAILED',error_message:render.kind==='video'
      ?'استغرقت الجولة وقتًا أطول من المعتاد. ستظهر في «صور تخيلية» إن اكتملت.':'استغرقت الصورة وقتًا أطول من المعتاد. ستظهر في «صور تخيلية» إن اكتملت.'}:current;
  })();
  following.set(projectKey,promise);
  promise.finally(()=>{if(following.get(projectKey)===promise)following.delete(projectKey);});
  return promise;
}
function followAlbum(projectKey,request,albumId,onChange){
  if(following.has(projectKey))return following.get(projectKey);
  const started=Date.now();
  const promise=(async()=>{
    let album={id:albumId,state:'RUNNING',items:[]};
    while(album.state==='RUNNING'&&Date.now()-started<ALBUM_LIMIT_MS){
      await sleep(POLL_MS);
      try{album=(await request({action:'album_status',album_id:albumId})).album||album;}
      catch(e){if(e?.code==='PHOTOREAL_NOT_FOUND')return {...album,state:'FAILED',error_message:ownerError(e)};}
      onChange?.(album);
    }
    return album;
  })();
  following.set(projectKey,promise);
  promise.finally(()=>{if(following.get(projectKey)===promise)following.delete(projectKey);});
  return promise;
}

// The project's renders as the owner sees them: single images, albums (their
// views together) and videos, newest first.
export function groupRenders(renders){
  const out=[],albums=new Map();
  for(const render of renders||[]){
    if(render?.kind==='album_item'&&render.album_id){
      let album=albums.get(render.album_id);
      if(!album){album={kind:'album',id:render.album_id,items:[],lighting:render.lighting,created_at:render.created_at};albums.set(render.album_id,album);out.push(album);}
      album.items.push(render);
      if((render.album_index||0)===0){album.lighting=render.lighting;album.created_at=render.created_at;}
    }else out.push(render);
  }
  for(const album of albums.values()){
    album.items.sort((a,b)=>(a.album_index||0)-(b.album_index||0));
    const states=new Set(album.items.map(i=>i.state));
    album.state=states.has('RUNNING')?'RUNNING':states.has('SUCCEEDED')?'SUCCEEDED':'FAILED';
  }
  return out;
}
// Finished stills a video can start from: newest first, an album's views in its order.
export function videoSources(renders){
  const still=r=>r?.state==='SUCCEEDED'&&r.image===true&&r.kind!=='video';
  return groupRenders(renders).flatMap(g=>g.kind==='album'?g.items.filter(still):still(g)?[g]:[]);
}
// «من الواجهة إلى المسبح»: the newest album with both views finished.
export function frontToPool(renders){
  for(const group of groupRenders(renders)){
    if(group.kind!=='album')continue;
    const front=group.items.find(i=>i.view_name==='front'&&i.state==='SUCCEEDED'),pool=group.items.find(i=>i.view_name==='pool'&&i.state==='SUCCEEDED');
    if(front&&pool)return {start:front,end:pool};
  }
  return null;
}

// «صور تخيلية»: the project's renders, listed apart from the engineering files.
// poolOf(revisionId): whether that version's model has a pool (true / false), or
// null when the page does not know (viewLabel).
export function createRenderGallery(panel,{projectId,request=client(projectId),poolOf=null}={}){
  const section=el('section',null,panel,'cw-renders');section.id='cwRenders';section.hidden=true;section.setAttribute('aria-labelledby','cwRendersTitle');
  el('h3','صور تخيلية',section).id='cwRendersTitle';
  el('p','صور وجولات للعرض أُعدّت بالذكاء الاصطناعي من لقطات المجسّم. ليست من ملفات التسليم الهندسية؛ المرجع هو المخططات والمجسّم.',section,'cw-muted');
  const list=el('div',null,section,'cw-actions pr-list');list.setAttribute('role','group');list.setAttribute('aria-label','صور تخيلية');
  let config=null,epoch=0,watching=null;
  const open=async(button,show)=>{button.disabled=true;try{await show();}catch(e){gallery.onError?.(ownerError(e));}finally{button.disabled=false;}};
  // An album opened from the list is read again first: the list may be older than
  // the album (live 2026-11-30: it read «(١ صور)» with six ready); the list follows.
  const openAlbum=async group=>{
    let album=group;
    try{const fresh=(await request({action:'album_status',album_id:group.id})).album;if(fresh?.items?.length)album=fresh;}catch(e){}
    const ready=a=>(a.items||[]).filter(i=>i.state==='SUCCEEDED').length;
    if(ready(album)!==ready(group))gallery.refresh();
    return showAlbum(request,album,{project:projectId(),pool:gallery.poolOf(album.items?.[0]?.revision_id)});
  };
  const gallery={section,request,
    config:()=>config,
    poolOf:revisionId=>(typeof poolOf==='function'?poolOf(revisionId):null)??null,
    // A list that could not be read (the network) is asked once more a little later.
    async refresh(again=true){
      const mine=++epoch;let data;
      try{data=await request({action:'list'});}
      catch(e){if(again)setTimeout(()=>{if(mine===epoch)gallery.refresh(false);},POLL_MS);return config;}
      if(mine!==epoch)return config;
      config=data;list.replaceChildren();
      const groups=groupRenders(data.renders||[]).filter(g=>g.state==='SUCCEEDED'||g.state==='RUNNING');
      const project=projectId();
      for(const group of groups){
        const label=group.kind==='album'?albumLabel(group)+' ('+photoCount(group.items.filter(i=>i.state==='SUCCEEDED').length)+')'
          :group.kind==='video'?videoName(group):renderLabel(group);
        if(group.state==='RUNNING'){el('p',label+' · قيد الإعداد…',list,'cw-muted pr-running');continue;}
        const b=el('button',label,list);b.type='button';
        if(group.kind==='album'){b.dataset.album=group.id;b.addEventListener('click',()=>open(b,()=>openAlbum(group)));}
        else if(group.kind==='video'){b.dataset.video=group.id;b.addEventListener('click',()=>open(b,()=>showVideo(request,group,{project})));}
        else{b.dataset.render=group.id;b.addEventListener('click',()=>open(b,()=>showRender(request,group,{project})));}
      }
      section.hidden=!groups.length;
      const running=(data.renders||[]).find(r=>r.state==='RUNNING');
      const key=running?(running.album_id||running.id):null;
      if(running&&watching!==key){
        watching=key;
        const done=running.kind==='album_item'?followAlbum(projectId(),request,running.album_id):follow(projectId(),request,running);
        done.then(()=>{watching=null;gallery.refresh();});
      }
      gallery.onConfig?.(data);
      return data;
    }};
  return gallery;
}

// A choice before a paid action: what it does, what it costs and what is left
// today; resolves with the choice, or null when cancelled.
function confirmDialog(title,build,startLabel){
  return new Promise(resolve=>{
    const dialog=newDialog(title,'pr-confirm');let chosen=null;
    const read=build(dialog);
    const actions=el('div',null,dialog,'cw-actions');
    const go=el('button',startLabel,actions,'cw-primary pr-start');go.type='button';
    const cancel=el('button','إلغاء',actions);cancel.type='button';
    go.addEventListener('click',()=>{chosen=read();dialog.close();});
    cancel.addEventListener('click',()=>dialog.close());
    openModal(dialog,go,()=>resolve(chosen));
  });
}
function radios(parent,name,options,selected,onChange){
  const group=el('div',null,parent,'pr-choices');group.setAttribute('role','radiogroup');
  const inputs=options.map(([value,label])=>{
    const row=el('label',null,group,'pr-choice');const input=el('input',null,row);input.type='radio';input.name=name;input.value=String(value);input.checked=String(value)===String(selected);
    el('span',label,row);input.addEventListener('change',()=>onChange?.(value));return input;});
  return {group,value:()=>inputs.find(i=>i.checked)?.value,inputs};
}

// The buttons in a 3D view: the time of day, a single image, an album and a
// video, and one line saying what happens, what it costs and what is left today.
// switchSource (an approved version with both models, from the workspace):
//   {preferred:'approved'|'designer', choose(source), open(source) -> the bar of
//   the model then shown, or null}.
export function attachPhotoreal(host,{projectId,revisionId=null,source='approved',gallery=null,request=gallery?.request||client(projectId),switchSource=null}={}){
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
  const more=el('div',null,bar,'pr-more');
  const albumButton=typeof host.acsViews?.still==='function'?el('button',ALBUM_LABEL,more,'pr-album-go'):null;if(albumButton)albumButton.type='button';
  const videoButton=el('button',videoLabel(5),more,'pr-video-go');videoButton.type='button';
  // «الالتقاط من»: the model the stills are drawn from, the approved one unless the owner chose.
  const MODEL_NAMES={approved:'النسخة المعتمدة',designer:'مجسّم المصمم'};
  let preferred=switchSource&&MODEL_NAMES[switchSource.preferred]?switchSource.preferred:source;
  const sourceButton=switchSource?el('button','',bar,'pr-source'):null;
  const showSource=()=>{if(!sourceButton)return;sourceButton.textContent='الالتقاط من: '+MODEL_NAMES[preferred];
    sourceButton.setAttribute('aria-label','الصور الواقعية تُلتقط من '+MODEL_NAMES[preferred]+'؛ اضغط للالتقاط من '+MODEL_NAMES[preferred==='approved'?'designer':'approved']);};
  if(sourceButton){sourceButton.type='button';showSource();
    sourceButton.addEventListener('click',()=>{preferred=preferred==='approved'?'designer':'approved';switchSource.choose?.(preferred);showSource();});}
  const note=el('p','',bar,'pr-note');note.setAttribute('role','status');note.setAttribute('aria-live','polite');
  const say=(text,bad=false)=>{note.textContent=text;note.classList.toggle('bad',bad);note.setAttribute('role',bad?'alert':'status');};
  let enabled=null,working=false,remaining=null,albumsLeft=null,videosLeft=null,unlimited=false,prices=DEFAULT_PRICES,renders=[];
  let perDay=null,albumsPerDay=null,videosPerDay=null;   // the server's own numbers (per_day…)
  function sync(){
    for(const b of choices){const on=b.dataset.lighting===lighting;b.setAttribute('aria-checked',String(on));b.tabIndex=on?0:-1;}
    go.disabled=working||enabled===false||remaining===0;
    if(albumButton)albumButton.disabled=working||enabled===false||albumsLeft===0;
    videoButton.disabled=working||enabled===false||videosLeft===0;
    lights.querySelectorAll('button').forEach(b=>{b.disabled=working||enabled===false;});
    if(sourceButton)sourceButton.disabled=working;
  }
  function idle(){
    if(enabled===false){say('الخدمة غير مفعّلة بعد.');return;}
    const left=unlimited?'':leftToday(remaining,perDay);
    say('تُرسل لقطة هذا العرض كما تراه إلى خدمة fal.ai لتصير صورة واقعية للعرض فقط (نحو '+money(prices.image)+' للصورة).'+left,remaining===0&&!unlimited);
  }
  function apply(data){
    enabled=data.enabled===true;unlimited=data.unlimited===true;remaining=Number.isInteger(data.remaining)?data.remaining:null;
    albumsLeft=Number.isInteger(data.albums_remaining)?data.albums_remaining:null;videosLeft=Number.isInteger(data.videos_remaining)?data.videos_remaining:null;
    const count=v=>Number.isInteger(v)&&v>0?v:null;
    perDay=count(data.per_day);albumsPerDay=count(data.albums_per_day);videosPerDay=count(data.videos_per_day);
    if(data.prices&&typeof data.prices==='object')prices={...DEFAULT_PRICES,...data.prices,video:{...DEFAULT_PRICES.video,...(data.prices.video||{})}};
    if(Array.isArray(data.renders))renders=data.renders;
    sync();
  }
  function configure(data){
    if(!data||!bar.isConnected)return;
    apply(data);
    const running=(data.renders||[]).find(r=>r.state==='RUNNING');
    if(running&&!working){if(running.kind==='album_item')watchAlbum(running.album_id);else if(running.kind==='video')watchVideo(running);else watch(running);}
    else if(!working)idle();
  }
  // A later list (after a render) brings the account's renders left today.
  if(gallery)gallery.onConfig=data=>{if(data&&bar.isConnected)apply(data);};
  const refreshed=async()=>{const data=await (gallery?gallery.refresh():request({action:'list'}).catch(()=>null));if(data&&bar.isConnected)apply(data);return data;};
  // What the model of a version has: this view's own six views for its version (the
  // third is «الفناء الجانبي» without a pool), else what the gallery knows.
  const poolOf=revision=>{
    if(revision===revisionId){const third=host.acsViews?.list?.()?.find(v=>v.name==='pool');if(third)return third.label!==NO_POOL;}
    return gallery?.poolOf?.(revision)??null;};
  const project=()=>projectId?.()||'';
  // A capture asked here while the owner's model is the other one: that model is
  // opened (the workspace's switchSource.open) and the capture goes on in its view.
  // True when the capture is not drawn here (it went on there, or could not start).
  async function moveTo(kind){
    if(!switchSource||preferred===source)return false;
    const name=preferred==='approved'?'مجسّم النسخة المعتمدة':'مجسّم المصمم';
    working=true;sync();say('جارٍ فتح '+name+' للالتقاط منه…');
    let next=null;try{next=await switchSource.open(preferred);}catch(e){next=null;}
    if(bar.isConnected){working=false;sync();idle();}
    if(next===api)return false;
    if(!next){if(bar.isConnected)say('تعذّر فتح '+name+' الآن؛ لم يُرسل شيء. حاول مرة أخرى بعد قليل.',true);return true;}
    if(kind==='album')next.album(lighting);else next.frame(kind,lighting);
    return true;
  }
  async function watch(render){
    working=true;sync();say('جارٍ إعداد الصورة الواقعية… تستغرق عادةً أقل من دقيقة، ويمكنك متابعة العمل.');
    const done=await follow(projectId(),request,render);
    working=false;
    if(done?.state==='SUCCEEDED'){
      if(remaining!=null&&!unlimited&&render.fresh)remaining=Math.max(0,remaining-1);
      idle();say('اكتملت الصورة الواقعية. تجدها أيضًا في «صور تخيلية».');
      if(bar.isConnected&&!render.quiet)try{await showRender(request,done,{project:project()});}catch(e){say(ownerError(e),true);}
    }else say(done?.error_message&&hasArabic(done.error_message)?done.error_message:FALLBACK,true);
    sync();await refreshed();
    return done;
  }
  async function single(quiet=false){
    say('جارٍ التقاط العرض…');
    const shot=await captureStill(host);
    say('جارٍ إرسال اللقطة…');
    const capture=bytesToBase64(new Uint8Array(await shot.blob.arrayBuffer()));
    const id=newId();
    const data=await request({action:'start',render_id:id,lighting,view_source:source,revision_id:revisionId||null,capture_base64:capture},START_TIMEOUT_MS);
    working=false;
    return watch({...data.render,fresh:true,quiet});
  }
  const refused=e=>{
    working=false;sync();say(ownerError(e),true);
    if(e?.code==='PHOTOREAL_NOT_CONFIGURED'){enabled=false;sync();}
    if(e?.code==='PHOTOREAL_ACCOUNT_DAILY_LIMIT'){remaining=0;sync();}
    if(e?.code==='PHOTOREAL_ALBUM_DAILY_LIMIT'){albumsLeft=0;sync();}
    if(e?.code==='PHOTOREAL_VIDEO_DAILY_LIMIT'){videosLeft=0;sync();}
  };
  go.addEventListener('click',async()=>{
    if(working||enabled===false)return;
    if(await moveTo('single'))return;
    working=true;sync();
    try{await single();}catch(e){refused(e);}
  });

  // ── «ألبوم صور واقعية (6 صور)» ─────────────────────────────────────────
  async function watchAlbum(albumId,fresh=false){
    working=true;sync();say('جارٍ إعداد صور الألبوم… تستغرق عادةً دقيقة إلى دقيقتين، ويمكنك متابعة العمل.');
    const album=await followAlbum(projectId(),request,albumId,current=>{
      const ready=(current.items||[]).filter(i=>i.state==='SUCCEEDED').length;
      if(bar.isConnected&&current.state==='RUNNING')say('جارٍ إعداد صور الألبوم… جاهزة '+arabicNumber(ready)+' من '+arabicNumber(current.size||6)+'.');
    });
    working=false;
    // The list re-reads now, before the gallery opens over it (live 2026-11-30: it was
    // read again only after the six images had loaded, and read «(١ صور)» meanwhile).
    const listed=refreshed();
    const ready=(album.items||[]).filter(i=>i.state==='SUCCEEDED').length,size=album.size||6;
    if(album.state==='SUCCEEDED'||ready>0){
      if(albumsLeft!=null&&!unlimited&&fresh)albumsLeft=Math.max(0,albumsLeft-1);
      say(ready===size?'اكتمل الألبوم. تجده أيضًا في «صور تخيلية».':'اكتمل الألبوم بـ'+arabicNumber(ready)+' من '+arabicNumber(size)+' صور؛ لم تُحسب الزوايا التي تعذّرت. تجده في «صور تخيلية».',ready!==size);
      if(bar.isConnected)try{await showAlbum(request,album,{project:project(),pool:poolOf(album.items?.[0]?.revision_id??revisionId)});}catch(e){say(ownerError(e),true);}
    }else if(album.state==='RUNNING')say('استغرق الألبوم وقتًا أطول من المعتاد. سيظهر في «صور تخيلية» إن اكتمل.',true);
    else{const failed=(album.items||[]).find(i=>hasArabic(i.error_message));say(failed?failed.error_message:'تعذّر إعداد الألبوم. لم يُحسب من ألبوماتك اليوم؛ حاول مرة أخرى.',true);}
    sync();await listed;
    return album;
  }
  async function runAlbum(){
    const views=host.acsViews.list();
    say('جارٍ ضبط الزوايا الست والتقاطها…');
    // All six first: the camera is back where the owner left it before anything is sent.
    const shots=[];for(const view of views)shots.push({view:view.name,shot:await captureStill(host,LONG_SIDE,view.name)});
    const albumId=newId();let opened=false,lastError=null;
    for(let index=0;index<shots.length;index++){
      say('جارٍ إرسال الزاوية '+arabicNumber(index+1)+' من '+arabicNumber(shots.length)+'…');
      const capture=bytesToBase64(new Uint8Array(await shots[index].shot.blob.arrayBuffer()));
      try{
        await request({action:'album',album_id:albumId,render_id:newId(),index,view:shots[index].view,lighting,view_source:source,revision_id:revisionId||null,capture_base64:capture},START_TIMEOUT_MS);
        opened=true;
      }catch(e){
        if(index===0)throw e;                       // nothing was sent: the album did not start
        lastError=e;if(ALBUM_STOP.has(e?.code))break;
      }
    }
    working=false;
    const album=await watchAlbum(albumId,opened);
    if(lastError&&album.state!=='RUNNING'&&!(album.items||[]).length)say(ownerError(lastError),true);
    return album;
  }
  albumButton?.addEventListener('click',async()=>{
    if(working||enabled===false)return;
    const names=(host.acsViews.list?.()||[]).map(v=>v.label).join('، ');
    const ok=await confirmDialog(ALBUM_LABEL,dialog=>{
      el('p','يضبط العرض ست زوايا بنفسه ثم يعيد الكاميرا إلى حيث تركتها: '+names+'.',dialog);
      el('p','الإضاءة: '+(LIGHT_NAMES[lighting]||''),dialog,'pr-line');
      el('p','التكلفة التقريبية: نحو '+money(prices.album)+' (٦ × '+money(prices.image)+').',dialog,'pr-line pr-cost');
      if(!unlimited&&albumsLeft!=null)el('p','متبقٍّ لك اليوم: '+arabicNumber(albumsLeft)+(albumsPerDay?' من '+arabicNumber(albumsPerDay):'')+' ألبوم.',dialog,'pr-line');
      el('p','تُرسل اللقطات الست إلى خدمة fal.ai لتصير صورًا واقعية للعرض فقط.',dialog,'cw-muted');
      return ()=>true;
    },'ابدأ الألبوم');
    if(!ok||working)return;
    if(await moveTo('album'))return;
    working=true;sync();
    try{await runAlbum();}catch(e){refused(e);}
  });

  // ── «جولة فيديو (5 ثوانٍ)» ─────────────────────────────────────────────
  async function watchVideo(render){
    working=true;sync();say('جارٍ إعداد جولة الفيديو… تستغرق عادةً دقيقتين إلى خمس، ويمكنك متابعة العمل.');
    const done=await follow(projectId(),request,render);
    working=false;
    if(done?.state==='SUCCEEDED'){
      if(videosLeft!=null&&!unlimited&&render.fresh)videosLeft=Math.max(0,videosLeft-1);
      say('اكتملت جولة الفيديو. تجدها أيضًا في «صور تخيلية».');
      if(bar.isConnected)try{await showVideo(request,done,{project:project()});}catch(e){say(ownerError(e,'تعذّر عرض جولة الفيديو الآن.'),true);}
    }else say(done?.error_message&&hasArabic(done.error_message)?done.error_message:'تعذّر إعداد جولة الفيديو الآن. حاول مرة أخرى بعد قليل.',true);
    sync();await refreshed();
    return done;
  }
  videoButton.addEventListener('click',async()=>{
    if(working||enabled===false)return;
    const stills=videoSources(renders).slice(0,12),pair=frontToPool(renders),pairPool=pair?poolOf(pair.end.revision_id):null;
    const choice=await confirmDialog('جولة فيديو',dialog=>{
      let duration=5,fromPair=false;
      const costLine=el('p','',dialog,'pr-line pr-cost');
      const cost=()=>{const clip=Number(prices.video[duration]);costLine.textContent=stills.length
        ?'التكلفة التقريبية: نحو '+money(clip)+' لجولة '+arabicNumber(duration)+' ثوانٍ.'
        :'لا توجد صورة واقعية بعد في هذا المشروع، فنُعدّ أولًا صورة من العرض الحالي (نحو '+money(prices.image)+') ثم الجولة منها (نحو '+money(clip)+')؛ المجموع نحو '+money(Number(prices.image)+clip)+'.';};
      el('p','المدة:',dialog,'pr-line');
      radios(dialog,'prDuration',[[5,'٥ ثوانٍ — نحو '+money(prices.video[5])],[10,'١٠ ثوانٍ — نحو '+money(prices.video[10])]],5,value=>{duration=Number(value);cost();});
      let list=null;
      if(stills.length){
        el('p','الصورة التي تبدأ منها الجولة:',dialog,'pr-line');
        list=radios(dialog,'prSource',stills.map(s=>[s.id,stillLabel(s,poolOf(s.revision_id))]),pair?.start.id||stills[0].id);
        if(pair){
          // The pool's words only for a model with a pool: else the side court's.
          const row=el('label',null,dialog,'pr-choice pr-pair');const box=el('input',null,row);box.type='checkbox';
          el('span',pairPool===false?'من الواجهة إلى الفناء الجانبي (تبدأ من صورة الواجهة وتنتهي بصورة الفناء الجانبي من الألبوم)'
            :'من الواجهة إلى المسبح (تبدأ من صورة الواجهة وتنتهي بصورة المسبح من الألبوم)',row);
          box.addEventListener('change',()=>{fromPair=box.checked;for(const input of list.inputs)input.disabled=fromPair;});
        }
      }
      if(!unlimited&&videosLeft!=null)el('p','متبقٍّ لك اليوم: '+arabicNumber(videosLeft)+(videosPerDay?' من '+arabicNumber(videosPerDay):'')+' جولة.',dialog,'pr-line');
      el('p','تُرسل الصورة المختارة إلى خدمة fal.ai لتصير مقطعًا قصيرًا للعرض فقط؛ الكاميرا تتحرك ببطء والمبنى كما هو.',dialog,'cw-muted');
      cost();
      return ()=>({duration,source:fromPair?pair.start.id:list?.value()||null,end:fromPair?pair.end.id:null});
    },'ابدأ الجولة');
    if(!choice||working)return;
    if(!choice.source&&await moveTo('video'))return;    // a still is made first: from the owner's model
    working=true;sync();
    try{
      let sourceId=choice.source;
      if(!sourceId){                                  // no still yet: one is made from this view first
        const still=await single(true);
        if(still?.state!=='SUCCEEDED')return;
        working=true;sync();sourceId=still.id;
      }
      say('جارٍ إرسال الصورة إلى خدمة الفيديو…');
      const body={action:'video',render_id:newId(),source_render_id:sourceId,duration:choice.duration};
      if(choice.end)body.end_render_id=choice.end;
      const data=await request(body,START_TIMEOUT_MS);
      working=false;
      await watchVideo({...data.render,fresh:true});
    }catch(e){refused(e);}
  });

  sync();
  const known=gallery?.config?.();
  if(known)configure(known);
  else{say('جارٍ التحقق من الخدمة…');(gallery?gallery.refresh():request({action:'list'})).then(data=>{if(data)configure(data);else{idle();sync();}}).catch(()=>{idle();sync();});}
  const pick=light=>{if(Object.hasOwn(LIGHT_NAMES,String(light)))lighting=light;sync();};
  const api={bar,inspect:()=>({lighting,enabled,remaining,albumsLeft,videosLeft,unlimited,working,note:note.textContent,disabled:go.disabled,
    albumDisabled:albumButton?albumButton.disabled:null,videoDisabled:videoButton.disabled,prices,source,preferred}),
    // From the other model's bar (moveTo): the album, already confirmed with its cost, goes on here.
    album(light){
      pick(light);if(working||enabled===false||!albumButton)return;
      working=true;sync();runAlbum().catch(refused);
    },
    // A single image (or the still a video starts from) waits for the owner's camera here.
    frame(kind,light){
      pick(light);if(working)return;
      say('هذا '+(source==='approved'?'مجسّم النسخة المعتمدة':'مجسّم المصمم')+': ضع الكاميرا حيث تريد ثم اضغط «'+(kind==='video'?videoLabel(5):'صورة واقعية بالذكاء الاصطناعي')+'».');
    }};
  return api;
}
// The account's renders left today as the note says it, with the server's own
// number (per_day; owner 2026-11-30: not a fixed five), or '' when the server
// tells no count: an exempt account, or a limit of 100 a day or more. The album
// and video dialogs say theirs with albums_per_day and videos_per_day alike.
export function leftToday(remaining,perDay){
  if(!Number.isInteger(remaining)||remaining<0)return '';
  const of=Number.isInteger(perDay)&&perDay>0?perDay:null;
  if(remaining>0)return ' متبقٍّ لك اليوم: '+arabicNumber(remaining)+(of?' من '+arabicNumber(of):'')+'.';
  if(of===1)return ' استخدمت صورتك اليوم؛ تتاح صورة جديدة بعد ٢٤ ساعة منها.';
  if(of===2)return ' استخدمت صورتيك اليوم؛ تتاح صورة جديدة بعد ٢٤ ساعة من أقدمهما.';
  return ' استخدمت صور اليوم كلها'+(of?' ('+arabicNumber(of)+')':'')+'؛ تتاح صورة جديدة بعد ٢٤ ساعة من أقدمها.';
}
