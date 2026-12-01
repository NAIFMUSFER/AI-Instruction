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

// «ACS-V7-L0.svg», «ACS-V7-all-floors.dxf», «ACS-V7-plan-all-floors.pdf»,
// «ACS-V7-model.gltf», «ACS-V7.ifc», «ACS-V7-review.json» for an approved export.
// format: svg|dxf|pdf|gltf|ifc|review; version: the revision's number; level:
// the floor's level_index, or 'all'; ext: the server's own (".svg").
export function exportFileName({format,version,level=null,ext}){
  const v=Number.isInteger(version)?'V'+version:'';
  const floor=level==='all'?'all-floors':Number.isInteger(level)?'L'+level:'';
  const what={pdf:'plan-all-floors',gltf:'model',review:'review',ifc:''}[format];
  const parts=['ACS',v,...(['svg','dxf'].includes(format)?[floor]:[what])].filter(Boolean);
  return asciiFileName(parts.join('-')+(ext||'.'+format),'ACS');
}
