// The approved version's 3D file, read as the account's viewer reads it: the compiler's glTF
// (its buffer embedded) made a binary glTF after its marker matches the chosen version and its
// receipt, the compiler's node names («KIND|F<n>|room|i») and the object sources its receipt
// vouches for. Moved out of ui/approved-viewer.mjs (owner 2026-12-17) so the visitor studio
// shows the same approved geometry: it is read here, never rebuilt in the browser.
// No DOM, no three: the viewer route and the studio route both import it.
import {decodeBase64} from './approved-files.mjs';
export {decodeBase64};

const other=()=>{throw new Error('ملف المجسّم لا يطابق النسخة المختارة.');};
export function glbFromDocument(file, revisionId, receipt) {
  const marker=file.extras?.acs_plan_baseline;
  if(marker?.revision_id!==revisionId || (receipt && ['revision_id','model_hash','content_hash','source_map_hash','provenance_hash'].some(key=>marker[key]!==receipt[key])))other();
  return binary(file);
}
// A draft drawn by the same builder (acs_edit_preview.draft_file): it carries its own marker, never
// an approval's, and is read against the saved plan it was drawn from.
export function draftGLB(file, revisionId, modelHash) {
  const marker=file?.extras?.acs_plan_draft;
  if(!marker||file.extras.acs_plan_baseline||marker.revision_id!==revisionId||!modelHash||marker.model_hash!==modelHash)other();
  return binary(file);
}
function binary(file) {
  if(file.buffers?.length!==1||file.images?.length||file.extensionsRequired?.length)throw new Error('تركيب ملف المجسّم غير مدعوم في العارض.');
  const buffer=file.buffers[0], prefix='data:application/octet-stream;base64,';
  if(typeof buffer.uri!=='string'||!buffer.uri.startsWith(prefix))throw new Error('ملف المجسّم يجب أن يحتوي بياناته كاملة.');
  const raw=decodeBase64(buffer.uri.slice(prefix.length));
  if(raw.length!==buffer.byteLength||raw.length>24*1024*1024)throw new Error('حجم بيانات المجسّم غير صالح.');
  const {uri,...own}=buffer;
  const json=new TextEncoder().encode(JSON.stringify({...file,buffers:[own]})), jsonSize=(json.length+3)&~3, binSize=(raw.length+3)&~3;
  const out=new Uint8Array(12+8+jsonSize+8+binSize), view=new DataView(out.buffer);
  view.setUint32(0,0x46546c67,true);view.setUint32(4,2,true);view.setUint32(8,out.length,true);
  view.setUint32(12,jsonSize,true);view.setUint32(16,0x4e4f534a,true);out.fill(32,20,20+jsonSize);out.set(json,20);
  view.setUint32(20+jsonSize,binSize,true);view.setUint32(24+jsonSize,0x004e4942,true);out.set(raw,28+jsonSize);
  return out.buffer;
}

export function embeddedGLB(bytes, revisionId, receipt=null) {
  return glbFromDocument(JSON.parse(new TextDecoder().decode(bytes)), revisionId, receipt);
}

export function nodeIdentity(name){
  const parts=String(name||'').split('|'),match=/^F(-?\d+)$/.exec(parts[1]||'');
  return {name:String(name||''),kind:parts[0],level:match?Number(match[1]):null,room:parts[2]||null};
}
const objectSourceKeys=['collection','element_id','kind','level_index','room_id','template'];
function objectSourceKey(source){
  if(!source||typeof source!=='object'||Array.isArray(source)||Object.keys(source).sort().join('|')!==objectSourceKeys.join('|'))return null;
  if(source.kind!=='element'||source.collection!=='objects'||!Number.isSafeInteger(source.level_index))return null;
  if(!['template','room_id','element_id'].every(key=>typeof source[key]==='string'&&source[key].trim()&&[...source[key]].length<=160))return null;
  return JSON.stringify([source.template,source.level_index,source.room_id,source.collection,source.element_id]);
}
// A displayed name is not mutation authority. The bytes and the receipt must
// agree before explicit compiler source extras can identify a canonical object.
export async function approvedObjectSources(bytes,marker,receipt,revisionId){
  const empty=()=>new Map();
  if(!receipt||marker?.revision_id!==revisionId||!Array.isArray(receipt.source_map)||receipt.source_map.length>50000||!globalThis.crypto?.subtle)return empty();
  for(const key of ['revision_id','model_hash','content_hash','provenance_hash','source_map_hash'])if(!marker[key]||receipt[key]!==marker[key])return empty();
  const digest=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',value)),byte=>byte.toString(16).padStart(2,'0')).join('');
  try{
    if(await digest(bytes)!==receipt.artifact_sha256)return empty();
    const canonical=JSON.stringify(receipt.source_map,(_,value)=>value&&typeof value==='object'&&!Array.isArray(value)?Object.fromEntries(Object.keys(value).sort().map(key=>[key,value[key]])):value);
    if(await digest(new TextEncoder().encode(canonical))!==marker.source_map_hash)return empty();
    const result=new Map(),ids=new Set();
    for(const row of receipt.source_map){
      if(typeof row?.source_id!=='string'||!row.source_id||ids.has(row.source_id))return empty();ids.add(row.source_id);
      const key=objectSourceKey(row.source);if(!key)continue;
      if(result.has(key))return empty();
      result.set(key,{source_id:row.source_id,source:{...row.source}});
    }
    return result;
  }catch(error){return empty();}
}
export function objectSourceFromExtras(extras,sources){
  const key=objectSourceKey(extras?.acs_object_source),row=key&&sources.get(key),repeat=extras?.acs_object_repeat_index;
  if(!row||!Number.isSafeInteger(repeat)||repeat<0)return null;
  return {source_id:row.source_id,source:{...row.source},repeat_index:repeat};
}
// One derived assembly may be serialized as many meshes. Group only the exact
// compiler identity, preserving level and owner; this is not a new canonical ID.
export function detailGroupKey(name){
  const parts=String(name||'').split('|');
  const rack=parts[0]==='FURN'&&/^(?:rack|goods|post|beam)(\d+)r(\d+)(?:L\d+(?:s\d+)?|p\d+)?$/.exec(parts[3]||'');
  return rack?[...parts.slice(0,3),'rack'+rack[1]+'r'+rack[2]].join('|'):String(name||'');
}
