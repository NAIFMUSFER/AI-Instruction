// The delivered files' checks and the approved file's reading, shared by the account and the
// visitor studio (owner 2026-12-17: «ابغى التصميم كامل سهل زي كذا»). core/approved-files.mjs
// checks a file against the chosen version; core/approved-gltf.mjs reads the approved 3D file.
// The account's viewer re-exports the same functions: one reading, never two.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {approvedModel,decodeBase64,verifyArtifactDelivery} from '../../public/app/core/approved-files.mjs';
import * as gltf from '../../public/app/core/approved-gltf.mjs';
import * as viewer from '../../public/app/ui/approved-viewer.mjs';

let checks=0;
const revision={id:'R1',version:2,model_hash:'a'.repeat(64),content_hash:'b'.repeat(64)};
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const fileFor=(bytes,extra={})=>({revision_id:'R1',receipt:{revision_id:'R1',model_hash:revision.model_hash,content_hash:revision.content_hash,artifact_bytes:bytes.byteLength,artifact_sha256:sha(bytes),...extra}});

// Base64, byte for byte, with the native decoder or without it.
{
  const src=Buffer.from([0,1,2,250,251,252,255,10,13]);
  assert.deepEqual(Buffer.from(decodeBase64(src.toString('base64'))),src);checks++;
  const native=Uint8Array.fromBase64;
  try{delete Uint8Array.fromBase64;assert.deepEqual(Buffer.from(decodeBase64(src.toString('base64'))),src);checks++;}
  finally{if(native)Uint8Array.fromBase64=native;}
  assert.equal(decodeBase64('').length,0);checks++;
  console.log('PASS: base64 decodes byte for byte');
}

// A file is the chosen version's own, or it is refused in plain Arabic.
{
  const bytes=new TextEncoder().encode('approved artifact');
  await verifyArtifactDelivery(fileFor(bytes),bytes,'gltf',revision,null);checks++;
  const refused=async(data,b=bytes,format='gltf',level=null)=>{
    await assert.rejects(()=>verifyArtifactDelivery(data,b,format,revision,level),/تعذّر مطابقة ملف التسليم مع النسخة المختارة/);checks++;};
  await refused({...fileFor(bytes),revision_id:'R2'});
  for(const key of ['revision_id','model_hash','content_hash','artifact_sha256'])await refused(fileFor(bytes,{[key]:'other'}));
  await refused(fileFor(bytes,{artifact_bytes:bytes.byteLength+1}));
  await refused(fileFor(bytes),new TextEncoder().encode('approved artifacT'));
  // A sheet names its level and its format.
  await verifyArtifactDelivery(fileFor(bytes,{level_index:1,format:'SVG'}),bytes,'svg',revision,1);checks++;
  await refused(fileFor(bytes,{level_index:0,format:'SVG'}),bytes,'svg',1);
  await refused(fileFor(bytes,{level_index:1,format:'DXF'}),bytes,'svg',1);
  console.log('PASS: a delivered file is checked against the chosen version before it is shown or saved');
}

// The version's model file: the building when it has levels and floors, else nothing.
{
  const enc=value=>new TextEncoder().encode(JSON.stringify(value));
  const building={levels:[{index:0}],floors:{'0':{rooms:[]}}};
  assert.deepEqual(approvedModel(enc(building)),building);checks++;
  for(const bad of [{floors:{}},{levels:[]},{levels:[],floors:null},[],null,7])assert.equal(approvedModel(enc(bad)),null),checks++;
  assert.throws(()=>approvedModel(new TextEncoder().encode('{')));checks++;
  console.log('PASS: the version\'s model is taken only when it has storeys and floors');
}

// The approved 3D file: one reading, re-exported by the account's viewer.
{
  for(const name of ['decodeBase64','embeddedGLB','nodeIdentity','approvedObjectSources','objectSourceFromExtras','detailGroupKey']){
    assert.equal(typeof gltf[name],'function',name);assert.equal(viewer[name],gltf[name],name+' is the shared one');checks+=2;
  }
  assert.equal(gltf.decodeBase64,decodeBase64,'one decoder');checks++;
  assert.deepEqual(gltf.nodeIdentity('ROOM|F1|majlis|0'),{name:'ROOM|F1|majlis|0',kind:'ROOM',level:1,room:'majlis'});checks++;
  assert.deepEqual(gltf.nodeIdentity('WALL|F-1'),{name:'WALL|F-1',kind:'WALL',level:-1,room:null});checks++;
  // A glTF whose marker names another version is refused; this one is made a GLB.
  const raw=Buffer.from([1,2,3,4,5,6,7,8]);
  const marker={revision_id:'R1',model_hash:'m',content_hash:'c',source_map_hash:'s',provenance_hash:'p'};
  const doc=()=>({asset:{version:'2.0'},extras:{acs_plan_baseline:{...marker}},buffers:[{byteLength:raw.length,uri:'data:application/octet-stream;base64,'+raw.toString('base64')}]});
  const glb=new DataView(gltf.embeddedGLB(new TextEncoder().encode(JSON.stringify(doc())),'R1',{...marker}));
  assert.equal(glb.getUint32(0,true),0x46546c67);assert.equal(glb.getUint32(4,true),2);assert.equal(glb.getUint32(8,true),glb.byteLength);checks+=3;
  assert.throws(()=>gltf.embeddedGLB(new TextEncoder().encode(JSON.stringify(doc())),'R2'),/لا يطابق النسخة المختارة/);checks++;
  assert.throws(()=>gltf.embeddedGLB(new TextEncoder().encode(JSON.stringify(doc())),'R1',{...marker,model_hash:'x'}),/لا يطابق النسخة المختارة/);checks++;
  // A draft's file carries its own marker: neither reader takes the other's for its own.
  const plan={revision_id:'R1',model_hash:'m'},draft=()=>({asset:{version:'2.0'},extras:{acs_plan_draft:{...plan}},buffers:doc().buffers});
  assert.equal(new DataView(gltf.draftGLB(draft(),'R1','m')).getUint32(0,true),0x46546c67);checks++;
  for(const [file,id,hash] of [[draft(),'R2','m'],[draft(),'R1','x'],[draft(),'R1',undefined],[doc(),'R1','m'],[{...draft(),extras:{...draft().extras,...doc().extras}},'R1','m'],[null,'R1','m']]){
    assert.throws(()=>gltf.draftGLB(file,id,hash),/لا يطابق النسخة المختارة/);checks++;
  }
  assert.throws(()=>gltf.embeddedGLB(new TextEncoder().encode(JSON.stringify(draft())),'R1'),/لا يطابق النسخة المختارة/);checks++;
  console.log('PASS: the approved 3D file is read once, by the module the account and the studio share');
}

// Neither shared module touches the page or three: every check above imports them and runs
// them in plain Node, with no DOM and no three. The workspace's single copy (no second
// verifyArtifactDelivery or bytes64, and no dead «/?studio=1» return path) is checked in
// test_approved_revision_race.mjs, which already reads the workspace for its race contract.
console.log('approved files: '+checks+' checks passed');
