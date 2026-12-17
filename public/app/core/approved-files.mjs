// The signed-in workspace's delivered files, checked against the version they belong to.
// Split out of ui/connected-workspace.mjs (owner 2026-12-17: «ابغى التصميم كامل سهل زي كذا»,
// the account moves into the visitor studio's layout): the studio's approved model reads a
// file with the same checks the account's 3D view and downloads do. No DOM, no three.
import {parseReviewFile} from './plan-review-packet.mjs';

// Audit 2026-11-29 (PERF-01): the native decoder where the browser has one, else a
// plain loop over the binary string (core/approved-gltf.mjs decodes embedded buffers with it).
export function decodeBase64(text){
  if(typeof Uint8Array.fromBase64==='function')return Uint8Array.fromBase64(text);
  const binary=atob(text),out=new Uint8Array(binary.length);
  for(let i=0;i<binary.length;i++)out[i]=binary.charCodeAt(i);
  return out;
}

// A delivered file is the chosen version's own: its receipt names that version, its
// hashes, its size and its SHA-256, and a sheet names its level and format. Anything
// else is refused in plain Arabic, before a byte is shown or saved.
export async function verifyArtifactDelivery(data, bytes, format, revision, levelIndex) {
  const mismatch = () => new Error('تعذّر مطابقة ملف التسليم مع النسخة المختارة. أعد فتح النسخة ثم حاول مجددًا.');
  if(format==='review'){
    const review = await parseReviewFile(new TextDecoder().decode(bytes));
    if(review.revision.id!==revision.id || review.revision.model_hash!==revision.model_hash ||
       review.revision.content_hash!==revision.content_hash)throw mismatch();
    return;
  }
  const receipt=data.receipt;
  if(data.revision_id!==revision.id || receipt?.revision_id!==revision.id ||
     receipt.model_hash!==revision.model_hash || receipt.content_hash!==revision.content_hash ||
     receipt.artifact_bytes!==bytes.byteLength)throw mismatch();
  if((format==='svg'||format==='dxf') && (receipt.level_index!==levelIndex || receipt.format!==format.toUpperCase()))throw mismatch();
  const digest=await crypto.subtle.digest('SHA-256',bytes);
  const sha=Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,'0')).join('');
  if(sha!==receipt.artifact_sha256)throw mismatch();
}

// The version's «model» file (its canonical building JSON), once checked: the building
// when it has levels and floors, else null (the 3D view then shows no furniture).
export function approvedModel(bytes){
  const building=JSON.parse(new TextDecoder().decode(bytes));
  return building&&typeof building==='object'&&Array.isArray(building.levels)&&building.floors&&typeof building.floors==='object'?building:null;
}
