// An independent reader for test_obj_export.py: three.js's own OBJLoader and MTLLoader
// (three 0.160, package.json) read the exported model.obj and model.mtl, and what they
// found is printed as JSON. Usage: node obj_reader_three.mjs <model.obj> <model.mtl>
import fs from 'node:fs';
import * as THREE from 'three';
import {OBJLoader} from 'three/examples/jsm/loaders/OBJLoader.js';
import {MTLLoader} from 'three/examples/jsm/loaders/MTLLoader.js';

const [objPath, mtlPath] = process.argv.slice(2);
const materials = new MTLLoader().parse(fs.readFileSync(mtlPath, 'utf8'), '');
materials.preload();
const group = new OBJLoader().setMaterials(materials).parse(fs.readFileSync(objPath, 'utf8'));
group.updateMatrixWorld(true);
const box = new THREE.Box3().setFromObject(group);
const objects = [];
let vertices = 0;
group.traverse(node => {
  if (!node.isMesh) return;
  const count = node.geometry.attributes.position.count;
  vertices += count;
  const list = Array.isArray(node.material) ? node.material : [node.material];
  objects.push({name: node.name, vertices: count, normals: node.geometry.attributes.normal?.count ?? 0,
    materials: list.map(m => m.name)});
});
const used = {};
for (const [name, info] of Object.entries(materials.materialsInfo)) used[name] = info;
const made = {};
for (const name of Object.keys(materials.materials)) {
  const m = materials.materials[name];
  made[name] = {transparent: m.transparent, opacity: m.opacity};
}
console.log(JSON.stringify({objects, vertices, min: box.min.toArray(), max: box.max.toArray(), materials: used, made}));
