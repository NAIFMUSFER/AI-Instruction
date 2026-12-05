// Owner brief 2026-12-05 («تكافؤ قبل/بعد … ضمن تفاوت موثّق»): the approved 3D file's two
// layouts (acs_compiler.GLTF_LAYOUTS), read by the viewer's own steps — the document
// to a binary glTF (ui/approved-viewer.mjs embeddedGLB), then the pinned three@0.160.0
// GLTFLoader — give the same parts. Tolerance: none. Every part's name and extras, its
// material, its place, and its positions, normals and UVs byte for byte and its
// triangles index for index. What differs is only what the layout is for: compact
// shares the arrays the parts repeat (normals, UVs, indices) and never a part's own
// positions, so a part is still one geometry of its own to select, hide or measure.
// tests/remediation/test_gltf_compact_layout.py says the same of the file's bytes.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {Box3} from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {embeddedGLB} from '../../public/app/ui/approved-viewer.mjs';

globalThis.ProgressEvent??=class { constructor(type,detail){this.type=type;Object.assign(this,detail);} };
const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const out=fs.mkdtempSync(path.join(os.tmpdir(),'acs-gltf-layouts-'));
let checks=0;const ok=(value,message)=>{assert.ok(value,message);checks++;};
const equal=(actual,expected,message)=>{assert.deepEqual(actual,expected,message);checks++;};
const warnings=[],warn=console.warn;console.warn=(...args)=>{warnings.push(args.join(' '));};

try{
  execFileSync(process.env.PYTHON||'python3',['tests/remediation/gltf_layout_fixture.py',out],{cwd:ROOT,stdio:['ignore','ignore','inherit']});
  const rows=JSON.parse(fs.readFileSync(path.join(out,'layouts.json'),'utf8'));
  equal(rows.map(row=>row.name),['approved','repeated','owner'],'the three models');

  // The viewer's own reading. An approved file goes through embeddedGLB, which also
  // holds it to its version and receipt; a raw compile has no approval to hold it to.
  async function load(row,layout){
    const bytes=fs.readFileSync(path.join(out,row.files[layout]));
    const input=row.revision?embeddedGLB(new Uint8Array(bytes),row.revision,row.receipts[layout]):bytes.toString('utf8');
    const {scene,parser}=await new GLTFLoader().parseAsync(input,'');
    scene.updateMatrixWorld(true);
    const parts=[];
    scene.traverse(object=>{
      if(!object.isMesh)return;
      const node=parser.json.nodes[parser.associations.get(object).nodes];
      parts.push({object,name:node.name,extras:node.extras??null});
    });
    return {parts,json:parser.json,bytes:bytes.length};
  }
  const bytesOf=array=>Buffer.from(array.buffer,array.byteOffset,array.byteLength);
  const look=material=>({name:material.name,type:material.type,color:material.color.getHex(),emissive:material.emissive.getHex(),
    opacity:material.opacity,transparent:material.transparent,roughness:material.roughness,metalness:material.metalness,side:material.side,
    map:Boolean(material.map)});
  const distinct=(parts,pick)=>new Set(parts.map(pick)).size;

  for(const row of rows){
    const legacy=await load(row,'legacy'),compact=await load(row,'compact'),name=row.name;
    ok(legacy.parts.length>20,name+': a model of many parts ('+legacy.parts.length+')');
    equal(compact.parts.length,legacy.parts.length,name+': as many parts');
    equal(compact.parts.map(part=>part.name),legacy.parts.map(part=>part.name),name+': the same parts in the same order, by name');
    equal(compact.parts.map(part=>part.extras),legacy.parts.map(part=>part.extras),name+': each part\'s extras (stair, object source, opening sources, site feature)');
    equal([compact.json.scenes,compact.json.materials,compact.json.extras],[legacy.json.scenes,legacy.json.materials,legacy.json.extras],
      name+': the scene, its materials and the approval marker');
    let triangles=0;
    for(let index=0;index<legacy.parts.length;index++){
      const a=legacy.parts[index].object,b=compact.parts[index].object,label=name+' part '+index+' '+legacy.parts[index].name;
      for(const attribute of ['position','normal','uv']){
        const x=a.geometry.attributes[attribute],y=b.geometry.attributes[attribute];
        assert.ok(x&&y&&x.itemSize===y.itemSize&&x.count===y.count,label+': '+attribute+' present, as many values');
        assert.ok(x.array instanceof Float32Array&&y.array instanceof Float32Array,label+': '+attribute+' stays 32-bit float');
        assert.ok(bytesOf(x.array).subarray(0,x.count*x.itemSize*4).equals(bytesOf(y.array).subarray(0,y.count*y.itemSize*4)),label+': '+attribute+' byte for byte');
      }
      assert.deepEqual(Object.keys(b.geometry.attributes).sort(),Object.keys(a.geometry.attributes).sort(),label+': no attribute more or less');
      const i=a.geometry.index,j=b.geometry.index;
      assert.ok(i&&j&&i.count===j.count&&i.count%3===0,label+': whole triangles, as many');
      assert.ok(i.array instanceof Uint32Array,label+': the legacy layout indexes in 32 bits, as before');
      assert.ok(j.array instanceof (b.geometry.attributes.position.count<=65535?Uint16Array:Uint32Array),label+': compact indexes in 16 bits where every vertex fits');
      for(let k=0;k<i.count;k++)if(i.array[k]!==j.array[k])assert.fail(label+': index '+k+' differs');
      assert.deepEqual(look(b.material),look(a.material),label+': the material');
      assert.deepEqual(b.matrixWorld.elements,a.matrixWorld.elements,label+': its place');
      // What the viewer measures a part by (its box in the world) is the part's own.
      assert.ok(new Box3().setFromObject(a).equals(new Box3().setFromObject(b)),label+': its box');
      triangles+=i.count/3;checks+=12;
    }
    ok(triangles>=12*legacy.parts.length,name+': '+triangles+' triangles, the same in both');

    // One geometry and one position array to a part in both layouts: selecting, hiding
    // or measuring one part never reaches another's.
    for(const [layout,read] of [['legacy',legacy],['compact',compact]]){
      equal(distinct(read.parts,part=>part.object.geometry),read.parts.length,name+' '+layout+': a geometry of its own to every part');
      equal(distinct(read.parts,part=>part.object.geometry.attributes.position),read.parts.length,name+' '+layout+': positions of its own to every part');
    }
    // What the layout is for. Legacy: nothing shared. Compact: the repeated arrays are one.
    for(const pick of [part=>part.object.geometry.attributes.normal,part=>part.object.geometry.attributes.uv,part=>part.object.geometry.index])
      equal(distinct(legacy.parts,pick),legacy.parts.length,name+' legacy: four arrays of its own to every part, as before');
    ok(distinct(compact.parts,part=>part.object.geometry.attributes.normal)<=compact.parts.length/4,name+' compact: the parts share their normals');
    ok(distinct(compact.parts,part=>part.object.geometry.index)<=compact.parts.length/4,name+' compact: the parts share their triangle indices');
    equal([legacy.json.accessors.length,legacy.json.bufferViews.length],[4*legacy.parts.length,4*legacy.parts.length],name+' legacy: four accessors and four views a part');
    ok(compact.json.accessors.length<legacy.json.accessors.length/2&&compact.json.bufferViews.length<=5,name+' compact: fewer than half the accessors, a view to each kind');
    ok(compact.bytes<=.75*legacy.bytes,name+': the compact file is at least a quarter smaller ('+legacy.bytes+' -> '+compact.bytes+' bytes)');
    ok(!compact.json.extensionsUsed&&!compact.json.extensionsRequired,name+': no extension, so no decoder to load');
  }

  // An approved file is held to its version in either layout, and to no other's.
  const approved=rows[0],other=fs.readFileSync(path.join(out,approved.files.compact));
  assert.throws(()=>embeddedGLB(new Uint8Array(other),'plan_of_another_version',approved.receipts.compact),/لا يطابق النسخة المختارة/);checks++;
  equal(Object.fromEntries(Object.entries(approved.receipts.compact).filter(([key])=>!['artifact_bytes','artifact_sha256','compiler_buffer_bytes'].includes(key))),
    Object.fromEntries(Object.entries(approved.receipts.legacy).filter(([key])=>!['artifact_bytes','artifact_sha256','compiler_buffer_bytes'].includes(key))),
    'one approval, one receipt but the file\'s size and hash');
  equal(warnings,[],'the loader reads both layouts without a warning');
}finally{
  console.warn=warn;
  fs.rmSync(out,{recursive:true,force:true});
}
console.log('ok — the pinned loader reads both layouts of the approved 3D file to the same parts ('+checks+' checks)');
