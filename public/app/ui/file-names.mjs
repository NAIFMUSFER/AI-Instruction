// The names of the files the connected workspace saves (live 2026-11-30, builds
// 2e48218 and f89d903): Chromium on a system whose locale is not UTF-8 (verified:
// LANG unset, headless and new headless alike) drops a blob link's Arabic
// `download` name and saves «download», with no extension, so a phone or Windows
// could not open the PDF, the plans or the model, and «تنزيل الكل» wrote six
// album images over one another. An ASCII name survives every path: every saved
// file says what it is and keeps its extension.
//
// Round 5 (2026-12-07): the owner named the project in Arabic and read it back in
// Latin letters («ACS-qyas-alada-fila-3-V1-plan-all-floors.pdf»). Only Chromium on
// desktop Linux drops an Arabic name, and only when the locale is not UTF-8 (verified
// again: LANG unset drops it, LANG=C.UTF-8 keeps it); Windows names files in UTF-16,
// and macOS, iOS, Android and ChromeOS in UTF-8. A page cannot read the locale, so
// where the system may be desktop Linux, or no browser is known, the ASCII name is
// kept; everywhere else the file carries the owner's own Arabic name
// («ACS-فيلا-العدة-3-V1-plan-all-floors.pdf», savedFileName() and projectName()).
export function keepsArabicNames(nav=typeof document==='undefined'?null:globalThis.navigator){
  if(!nav)return false;
  const said=String(nav.userAgent??'')+' '+String(nav.userAgentData?.platform??'')+' '+String(nav.platform??'');
  if(/Android|CrOS|Chrome OS|Chromium OS|iPhone|iPad|iPod/i.test(said))return true;
  return !/Linux|X11|BSD|SunOS/i.test(said);
}

// What a file system refuses or misreads in a name: «/ \ : * ? " < > |» and control
// characters (made a dash), and the invisible marks — direction overrides, isolates,
// zero-width joiners, the byte-order mark — that can make «fdp.exe» show as «exe.pdf»
// (taken out).
const UNSAFE=/[\\/:*?"<>|\u0000-\u001F\u007F-\u009F]+/g;
const HIDDEN=/[\u00AD\u061C\u180E\u200B-\u200F\u202A-\u202E\u2060-\u2064\u2066-\u206F\uFEFF]/g;
const bytes=c=>{const p=c.codePointAt(0);return p<0x80?1:p<0x800?2:p<0x10000?3:4;};

// `name` as it is saved: where the browser keeps Arabic (keepsArabicNames), the
// owner's words as written, NFKC, with UNSAFE runs a dash, HIDDEN marks out, white
// space one space, no dot, dash or space at either end, at most 180 bytes (UTF-8,
// cut between words) before the extension, which is kept in ASCII; a name with nothing left is
// `fallback`. Anywhere else, asciiFileName().
export function savedFileName(name,fallback='ACS-file',arabic=keepsArabicNames()){
  if(!arabic)return asciiFileName(name,fallback);
  const text=String(name??'').normalize('NFKC').replace(HIDDEN,''),dot=text.lastIndexOf('.');
  const ext=dot>0?text.slice(dot+1).replace(/[^A-Za-z0-9]/g,'').slice(0,10).toLowerCase():'';
  const trim=value=>value.replace(/^[\s._-]+|[\s._-]+$/g,'');
  const tidy=trim((dot>0?text.slice(0,dot):text).replace(UNSAFE,'-').replace(/\s+/g,' ').replace(/-{2,}/g,'-'));
  let stem='',size=0,cut=false;
  for(const c of tidy){size+=bytes(c);if(size>180){cut=true;break;}stem+=c;}
  const between=cut?Math.max(stem.lastIndexOf(' '),stem.lastIndexOf('-')):-1;   // a long name is cut between words
  stem=trim(between>stem.length/2?stem.slice(0,between):stem);
  return (stem||asciiFileName(fallback,'ACS-file'))+(ext?'.'+ext:'');
}

// `name` in ASCII: letters, digits, «.», «_» and «-» kept, anything else (Arabic,
// spaces, slashes) a dash; a stem that had letters outside ASCII is put after
// `fallback`, and one with nothing left is `fallback`. The extension is kept.
export function asciiFileName(name,fallback='ACS-file'){
  const text=String(name??'').normalize('NFKC'),dot=text.lastIndexOf('.');
  const ext=dot>0?text.slice(dot+1).replace(/[^A-Za-z0-9]/g,'').slice(0,10).toLowerCase():'';
  const raw=dot>0?text.slice(0,dot):text;
  const tidy=value=>value.replace(/[^A-Za-z0-9._-]+/g,'-').replace(/-{2,}/g,'-').replace(/^[-._]+|[-._]+$/g,'');
  const stem=tidy(raw).slice(0,100),lost=/[^\x20-\x7E]/.test(raw);
  const out=!stem?tidy(fallback):lost?tidy(fallback)+'-'+stem:stem;
  return (out||'ACS-file')+(ext?'.'+ext:'');
}

// The project's name in a file name, in ASCII (launch test 2026-12-06, L3-15: every
// project downloaded «ACS-V1-plan-all-floors.pdf» or «plans.pdf», so the files of two
// projects overwrote each other or became «(1)»). Arabic letters are written in Latin
// letters, as the name is said: «قياس-العدة-فيلا-3» → «qyas-alada-fila-3», «إطلاق2-مستودع»
// → «itlaq2-mstuda»; Latin letters and digits stay (lower case), Arabic-Indic digits
// become 0-9, anything else separates words. At most 40 characters, cut between
// words. A name with nothing left gives the project's id, eight characters.
const LATIN={'ا':'a','أ':'a','إ':'i','آ':'a','ٱ':'a','ء':'','ؤ':'u','ئ':'y','ب':'b','ت':'t','ث':'th','ج':'j','ح':'h','خ':'kh',
  'د':'d','ذ':'dh','ر':'r','ز':'z','س':'s','ش':'sh','ص':'s','ض':'d','ط':'t','ظ':'z','ع':'a','غ':'gh','ف':'f','ق':'q','ك':'k',
  'ل':'l','م':'m','ن':'n','ه':'h','ة':'a','ى':'a','پ':'p','چ':'ch','ڤ':'v','گ':'g','ک':'k','ی':'y'};
const ALIF=new Set(['ا','أ','إ','آ','ٱ','ى']);
function latinWord(word){
  const chars=[...word];let text='',start=0;
  if(chars.length>3&&chars[0]==='ا'&&chars[1]==='ل'){text='al';start=2;}   // the article «ال»
  for(let i=start;i<chars.length;i++){
    const c=chars[i];
    if(/[A-Za-z0-9]/.test(c)){text+=c.toLowerCase();continue;}
    // «و» and «ي» are consonants at a word's start or beside an alif («الزاوية», «قياس»),
    // and long vowels between consonants («فيلا» fila, «مستودع» mstuda).
    if(c==='و'||c==='ي'){const consonant=i===start||ALIF.has(chars[i-1])||ALIF.has(chars[i+1]);text+=c==='و'?(consonant?'w':'u'):(consonant?'y':'i');continue;}
    text+=LATIN[c]??'';
  }
  return text;
}
export function projectSlug(name,id=''){
  const words=String(name??'').normalize('NFKC').replace(/[ً-ٰٟـ]/g,'')   // harakat, tatweel
    .replace(/[٠-٩]/g,d=>String(d.charCodeAt(0)-0x660)).replace(/[۰-۹]/g,d=>String(d.charCodeAt(0)-0x6F0))
    .split(/[^A-Za-z0-9ء-يٱ-ۓ]+/).map(latinWord).filter(Boolean);
  let slug='';
  for(const word of words){const next=slug?slug+'-'+word:word;if(next.length>40){if(!slug)slug=word.slice(0,40);break;}slug=next;}
  return slug||String(id??'').replace(/[^A-Za-z0-9]/g,'').slice(0,8).toLowerCase();
}

// The project's name in a file name. Where the browser keeps Arabic, the owner's own
// words, joined by «-» («فيلا العدة 3» → «فيلا-العدة-3»; letters, marks and digits as
// written, anything else separates words), at most 40 characters cut between words;
// anywhere else projectSlug(). A name with nothing left gives the project's id.
export function projectName(name,id='',arabic=keepsArabicNames()){
  if(!arabic)return projectSlug(name,id);
  const words=String(name??'').normalize('NFKC').replace(HIDDEN,'').split(/[^\p{L}\p{M}\p{N}]+/u).filter(Boolean);
  let out='';
  for(const word of words){const next=out?out+'-'+word:word;if([...next].length>40){if(!out)out=[...word].slice(0,40).join('');break;}out=next;}
  return out||projectSlug('',id);
}

// «ACS-V7-L0.svg», «ACS-V7-all-floors.dxf», «ACS-V7-plan-all-floors.pdf»,
// «ACS-V7-model.gltf», «ACS-V7.ifc», «ACS-V7-review.json» for an approved export.
// format: svg|dxf|pdf|gltf|ifc|review; version: the revision's number; level:
// the floor's level_index, or 'all'; ext: the server's own (".svg"). project: the
// project's projectName, after «ACS» («ACS-فيلا-العدة-3-V7-plan-all-floors.pdf», or
// «ACS-qyas-alada-fila-3-V7-plan-all-floors.pdf» where Arabic may be dropped).
export function exportFileName({format,version,level=null,ext,project='',arabic=keepsArabicNames()}){
  const v=Number.isInteger(version)?'V'+version:'';
  const floor=level==='all'?'all-floors':Number.isInteger(level)?'L'+level:'';
  const what={pdf:'plan-all-floors',gltf:'model',review:'review',ifc:''}[format];
  const parts=['ACS',project,v,...(['svg','dxf'].includes(format)?[floor]:[what])].filter(Boolean);
  return savedFileName(parts.join('-')+(ext||'.'+format),'ACS',arabic);
}

// A file the AI designer delivered (step ٣ «ملفات التصميم»), saved with the project,
// the version it made and «designer», so it is never taken for the approved set of
// step ٤: «plans.pdf» → «ACS-فيلا-العدة-3-V1-designer-plans.pdf» (where Arabic may
// be dropped, «ACS-qyas-alada-fila-3-V1-designer-plans.pdf»). version: the designer's
// version, when known.
export function designerFileName({name,version=null,project='',arabic=keepsArabicNames()}){
  const text=String(name??''),dot=text.lastIndexOf('.');
  const stem=dot>0?text.slice(0,dot):text,ext=dot>0?text.slice(dot):'';
  const parts=['ACS',project,Number.isInteger(version)?'V'+version:'','designer',savedFileName(stem,'file',arabic)].filter(Boolean);
  return savedFileName(parts.join('-')+ext,'ACS-designer',arabic);
}
