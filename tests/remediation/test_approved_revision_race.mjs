import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {createHash, webcrypto} from 'node:crypto';
import {exportFileName} from '../../public/app/ui/file-names.mjs';
// Execute the production export boundary with delayed artifact and loader replies.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const body=source.slice(source.indexOf('async function exportFile('),source.indexOf('function showViewerFallback('));
const defer=()=>{let resolve;const promise=new Promise(r=>{resolve=r;});return{promise,resolve};};
const revision={id:'R1',version:3,model_hash:'a'.repeat(64),content_hash:'b'.repeat(64)};
const bytes=new TextEncoder().encode('approved artifact');
const receipt={revision_id:'R1',model_hash:revision.model_hash,content_hash:revision.content_hash,
 artifact_bytes:bytes.length,artifact_sha256:createHash('sha256').update(bytes).digest('hex')};
const response={revision_id:'R1',data_base64:Buffer.from(bytes).toString('base64'),filename:'R1.gltf',mime:'model/gltf+json',receipt};
function setup(){
 const nodes=new Map(),mounted=[],downloads=[],stills=[],replies=defer();let disposed=0;
 const $=id=>{if(!nodes.has(id))nodes.set(id,{hidden:true,value:'0',dataset:{},replaceChildren(){}});return nodes.get(id);};
 const context=vm.createContext({$,state:{revision_id:'R1'},packet:{revision,projections:[{level_index:0}]},revisionEpoch:1,viewerEpoch:1,activeStep:4,viewerDispose:null,api:()=>replies.promise,bytes64:s=>new Uint8Array(Buffer.from(s,'base64')),crypto:webcrypto,Uint8Array,exportFileName,showApprovedGLTF:async(c,b,id,options)=>{assert.equal(options.isCurrent(),true);mounted.push(id);return()=>{disposed++;};},status(){},download:(...args)=>downloads.push(args),photoreal:(host,source,id)=>stills.push([source,id]),clearViewer:()=>{context.viewerEpoch++;},showViewerFallback(){throw new Error('unexpected fallback');},JSON});
 vm.runInContext(body+';globalThis.invoke=exportFile',context);return{context,mounted,downloads,stills,replies,get disposed(){return disposed;}};
}
for(const [name,change,display]of[
 ['late R1 after R2',c=>{c.state={revision_id:'R2'};c.revisionEpoch++;c.viewerEpoch++;},true],
 ['leaving 3D while artifact pending',c=>{c.activeStep=3;c.viewerEpoch++;},true],
 ['download after revision change',c=>{c.state={revision_id:'R2'};c.revisionEpoch++;},false],
 ['sign out while pending',c=>{c.state=null;c.revisionEpoch++;},true],
]){
 const run=setup(),work=run.context.invoke('gltf',display);change(run.context);run.replies.resolve(response);await work;
 assert.deepEqual(run.mounted,[],name);assert.deepEqual(run.downloads,[],name);assert.deepEqual(run.stills,[],name);console.log('PASS: '+name);
}
{
 const run=setup(),work=run.context.invoke('gltf',true);run.replies.resolve(response);await work;
 assert.deepEqual(run.mounted,['R1']);assert.equal(typeof run.context.viewerDispose,'function');
 // The photoreal button (ui/photoreal.mjs) is mounted on the approved view of R1 only.
 assert.deepEqual(run.stills,[['approved','R1']]);console.log('PASS: current revision mounts with captured R1 identity');
}
{
 const run=setup(),loader=defer(),started=defer();let disposed=0;
 run.context.showApprovedGLTF=()=>{started.resolve();return loader.promise;};
 const work=run.context.invoke('gltf',true);run.replies.resolve(response);await started.promise;
 run.context.revisionEpoch++;run.context.state={revision_id:'R2'};loader.resolve(()=>{disposed++;});await work;
 assert.equal(disposed,1);assert.equal(run.context.viewerDispose,null);console.log('PASS: late viewer construction is disposed and never retained');
}

for(const [label,changed] of [
 ['another response revision',{...response,revision_id:'R2'}],
 ['wrong canonical model',{...response,receipt:{...receipt,model_hash:'c'.repeat(64)}}],
 ['different locked content',{...response,receipt:{...receipt,content_hash:'d'.repeat(64)}}],
 ['wrong attached bytes',{...response,data_base64:Buffer.from('changed! artifact').toString('base64')}],
 ['missing receipt',{...response,receipt:null}],
]){
 for(const display of [true,false]){
  const run=setup(),work=run.context.invoke('gltf',display);
  run.replies.resolve(changed);
  await assert.rejects(work,undefined,label+' must be refused before presentation or download');
  assert.equal(run.mounted.length,0);assert.equal(run.downloads.length,0);
 }
 console.log('PASS: approved delivery rejects '+label);
}

for(const fmt of ['svg','dxf']){
 const run=setup(),work=run.context.invoke(fmt,false);
 run.replies.resolve({...response,receipt:{...receipt,format:fmt.toUpperCase(),level_index:0}});
 await work;assert.equal(run.downloads.length,1,'one file per tap for the owner');
 // Live 2026-11-30: an Arabic name was saved as «download», no extension. ASCII, with the floor and the extension.
 assert.equal(run.downloads[0][1],'ACS-V3-L0.gltf');
 const engineer=setup();engineer.context.$('cwEngineerIds').checked=true;const both=engineer.context.invoke(fmt,false);
 engineer.replies.resolve({...response,receipt:{...receipt,format:fmt.toUpperCase(),level_index:0}});await both;
 // Owner 2026-11-29: a second download right after the file made a phone show this
 // JSON instead of the file. The receipt waits behind its own button, in UTF-8.
 assert.equal(engineer.downloads.length,1,'one file per tap, in the engineer view too');
 const button=engineer.context.$('cwReceiptDownload');assert.equal(button.hidden,false,'the receipt is offered');button.onclick();
 assert.equal(engineer.downloads.length,2);assert.equal(engineer.downloads[1][1],'ACS-V3-L0-manifest.json');assert.equal(engineer.downloads[1][2],'application/json;charset=utf-8');
 const wrong=setup(),pending=wrong.context.invoke(fmt,false);
 wrong.replies.resolve({...response,receipt:{...receipt,format:fmt.toUpperCase(),level_index:1}});
 await assert.rejects(pending);assert.equal(wrong.downloads.length,0);
 console.log('PASS: '+fmt.toUpperCase()+' delivery binds the requested floor and format');
}

// QA E-4 (2026-11-29): every floor in one SVG or DXF. The request asks for level
// "all", the receipt must say "all", and a single-floor receipt is refused.
for(const fmt of ['svg','dxf']){
 const sent=[],run=setup();run.context.api=body=>{sent.push(body);return run.replies.promise;};
 const work=run.context.invoke(fmt,false,true);
 run.replies.resolve({...response,receipt:{...receipt,format:fmt.toUpperCase(),level_index:'all'}});
 await work;assert.equal(sent[0].level_index,'all');assert.equal(run.downloads.length,1);
 assert.equal(run.downloads[0][1],'ACS-V3-all-floors.gltf');
 const single=setup(),pending=single.context.invoke(fmt,false,true);
 single.replies.resolve({...response,receipt:{...receipt,format:fmt.toUpperCase(),level_index:0}});
 await assert.rejects(pending);assert.equal(single.downloads.length,0);
 console.log('PASS: '+fmt.toUpperCase()+' all-floors delivery binds every floor');
}
