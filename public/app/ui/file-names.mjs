// The names of the files the connected workspace saves (live 2026-11-30, builds
// 2e48218 and f89d903): Chromium on a system whose locale is not UTF-8 (verified:
// LANG unset, headless and new headless alike) drops a blob link's Arabic
// `download` name and saves «download», with no extension, so a phone or Windows
// could not open the PDF, the plans or the model, and «تنزيل الكل» wrote six
// album images over one another. An ASCII name survives every path, so every
// saved file is named in ASCII, says what it is and keeps its extension; the
// Arabic stays on the buttons and in the status line.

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

// «ACS-V7-L0.svg», «ACS-V7-all-floors.dxf», «ACS-V7-plan-all-floors.pdf»,
// «ACS-V7-model.gltf», «ACS-V7.ifc», «ACS-V7-review.json» for an approved export.
// format: svg|dxf|pdf|gltf|ifc|review; version: the revision's number; level:
// the floor's level_index, or 'all'; ext: the server's own (".svg"). project: the
// project's projectSlug, after «ACS» («ACS-qyas-alada-fila-3-V7-plan-all-floors.pdf»).
export function exportFileName({format,version,level=null,ext,project=''}){
  const v=Number.isInteger(version)?'V'+version:'';
  const floor=level==='all'?'all-floors':Number.isInteger(level)?'L'+level:'';
  const what={pdf:'plan-all-floors',gltf:'model',review:'review',ifc:''}[format];
  const parts=['ACS',project,v,...(['svg','dxf'].includes(format)?[floor]:[what])].filter(Boolean);
  return asciiFileName(parts.join('-')+(ext||'.'+format),'ACS');
}

// A file the AI designer delivered (step ٣ «ملفات التصميم»), saved with the project,
// the version it made and «designer», so it is never taken for the approved set of
// step ٤: «plans.pdf» → «ACS-qyas-alada-fila-3-V1-designer-plans.pdf». version: the
// designer's version, when known.
export function designerFileName({name,version=null,project=''}){
  const text=String(name??''),dot=text.lastIndexOf('.');
  const stem=dot>0?text.slice(0,dot):text,ext=dot>0?text.slice(dot):'';
  const parts=['ACS',project,Number.isInteger(version)?'V'+version:'','designer',asciiFileName(stem,'file')].filter(Boolean);
  return asciiFileName(parts.join('-')+ext,'ACS-designer');
}
