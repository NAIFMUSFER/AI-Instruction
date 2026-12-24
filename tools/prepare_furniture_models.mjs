// Prepares one Poly Haven glTF as a furniture piece (public/assets/furniture/, listed by
// tools/build_furniture_models.py, whose RECIPES give each piece's settings).
//
//   node tools/prepare_furniture_models.mjs <in.gltf> <out.glb> <ratio> <texSize> <keepNormal 0|1> <error> [rough] [turn] [hue] [tint]
//
// The last four are for pieces made from a picture: such a file names no surface (glTF then reads
// it as bare metal), so `rough` makes it a plain surface of that roughness; `turn` turns the piece by
// that many degrees so its front faces +z; `hue` turns its colours by that many degrees (whites and
// greys stay as they are), and `hue,saturation` also fades them (20,0.25 leaves a quarter); `tint` (r,g,b, each 0 to 1) multiplies them, so a white sofa is warm.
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
const [,,inp,out,ratio,size,keepNormal,err,rough,turn='0',hue='0',tint='']=process.argv;
const io=new NodeIO().registerExtensions(ALL_EXTENSIONS);
const doc=await io.read(inp);
const root=doc.getRoot();
for(const a of root.listAnimations())a.dispose();
if(keepNormal==='0')for(const m of root.listMaterials()){const t=m.getNormalTexture();m.setNormalTexture(null);}
// the ARM texture's AO channel: three uses occlusion only with a second UV in r160; drop it
for(const m of root.listMaterials())m.setOcclusionTexture(null);
if(rough)for(const m of root.listMaterials())m.setMetallicFactor(0).setRoughnessFactor(+rough);
if(tint)for(const m of root.listMaterials())m.setBaseColorFactor([...tint.split(',').map(Number),1]);
if(+turn){const a=+turn*Math.PI/360,node=doc.createNode('turned').setRotation([0,Math.sin(a),0,Math.cos(a)]);
  for(const scene of root.listScenes()){for(const child of scene.listChildren()){scene.removeChild(child);node.addChild(child);}scene.addChild(node);}}
const [angle,saturation=1]=hue.split(',').map(Number);
if(angle||saturation!==1)for(const m of root.listMaterials()){const t=m.getBaseColorTexture();if(t)t.setImage(await sharp(t.getImage()).modulate({hue:((angle%360)+360)%360,saturation}).png().toBuffer()).setMimeType('image/png');}
await MeshoptSimplifier.ready;
const steps=[dedup(),flatten(),join(),weld()];
if(+ratio<1)steps.push(simplify({simplifier:MeshoptSimplifier,ratio:+ratio,error:+err,lockBorder:false}));
steps.push(prune(),textureCompress({encoder:sharp,targetFormat:'webp',resize:[+size,+size],quality:82}),quantize(),prune());
await doc.transform(...steps);
await io.write(out,doc);
let tris=0;for(const mesh of root.listMeshes())for(const p of mesh.listPrimitives())tris+=(p.getIndices()?.getCount()??p.getAttribute('POSITION').getCount())/3;
console.log(out.split('/').pop().padEnd(32),(await import('fs')).statSync(out).size,'bytes',tris,'tris',root.listTextures().length,'tex');
