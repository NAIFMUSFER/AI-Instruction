// Prepares one Poly Haven glTF as a furniture piece (public/assets/furniture/, listed by
// tools/build_furniture_models.py, whose RECIPES give each piece's settings).
//
//   node tools/prepare_furniture_models.mjs <in.gltf> <out.glb> <ratio> <texSize> <keepNormal 0|1> <error>
//
// Run by hand, once per piece, from a scratch folder that has
//   npm i @gltf-transform/core@4.1.1 @gltf-transform/extensions@4.1.1 @gltf-transform/functions@4.1.1 meshoptimizer sharp
// These are NOT the project's dependencies (package.json): nothing in CI or on the site runs
// this file. Then `python3 tools/build_furniture_models.py --manifest` lists the result.
import {NodeIO} from '@gltf-transform/core';
import {ALL_EXTENSIONS} from '@gltf-transform/extensions';
import {weld,simplify,quantize,textureCompress,prune,dedup,join,flatten,resample} from '@gltf-transform/functions';
import {MeshoptSimplifier} from 'meshoptimizer';
import sharp from 'sharp';
const [,,inp,out,ratio,size,keepNormal,err]=process.argv;
const io=new NodeIO().registerExtensions(ALL_EXTENSIONS);
const doc=await io.read(inp);
const root=doc.getRoot();
for(const a of root.listAnimations())a.dispose();
if(keepNormal==='0')for(const m of root.listMaterials()){const t=m.getNormalTexture();m.setNormalTexture(null);}
// the ARM texture's AO channel: three uses occlusion only with a second UV in r160; drop it
for(const m of root.listMaterials())m.setOcclusionTexture(null);
await MeshoptSimplifier.ready;
const steps=[dedup(),flatten(),join(),weld()];
if(+ratio<1)steps.push(simplify({simplifier:MeshoptSimplifier,ratio:+ratio,error:+err,lockBorder:false}));
steps.push(prune(),textureCompress({encoder:sharp,targetFormat:'webp',resize:[+size,+size],quality:82}),quantize(),prune());
await doc.transform(...steps);
await io.write(out,doc);
let tris=0;for(const mesh of root.listMeshes())for(const p of mesh.listPrimitives())tris+=(p.getIndices()?.getCount()??p.getAttribute('POSITION').getCount())/3;
console.log(out.split('/').pop().padEnd(32),(await import('fs')).statSync(out).size,'bytes',tris,'tris',root.listTextures().length,'tex');
