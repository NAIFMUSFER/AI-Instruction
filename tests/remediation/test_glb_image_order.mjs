// Task #246: the visitor's GLB is the same file each time it is exported.
// three.js writes each texture image when its read finishes, so two images can swap
// places (CI 2026-12-17: images 1 and 2 swapped bufferViews, the file came out 4 bytes
// shorter). glbInImageOrder puts the image tail back in image order.
import assert from 'node:assert/strict';
import { glbInImageOrder } from '../../public/app/core/glb-order.mjs';

let checks = 0;
const same = (a, b, m) => { assert.deepEqual(a, b, m); checks++; };

// A GLB laid out as GLTFExporter lays it out: JSON padded with spaces, then BIN.
function glb(json, bin) {
  const text = new TextEncoder().encode(JSON.stringify(json));
  const textLength = (text.byteLength + 3) & ~3;
  const binLength = (bin.byteLength + 3) & ~3;
  const out = new ArrayBuffer(28 + textLength + binLength);
  const view = new DataView(out);
  view.setUint32(0, 0x46546c67, true); view.setUint32(4, 2, true); view.setUint32(8, out.byteLength, true);
  view.setUint32(12, textLength, true); view.setUint32(16, 0x4e4f534a, true);
  const bytes = new Uint8Array(out);
  bytes.fill(0x20, 20, 20 + textLength); bytes.set(text, 20);
  view.setUint32(20 + textLength, binLength, true); view.setUint32(24 + textLength, 0x004e4942, true);
  bytes.set(bin, 28 + textLength);
  return out;
}
const fill = (n, c) => new Uint8Array(n).fill(c.charCodeAt(0));
const bin = (...parts) => { const out = new Uint8Array(parts.reduce((s, p) => s + p.length, 0)); let at = 0; for (const p of parts) { out.set(p, at); at += p.length; } return out; };
const asJson = (buffer) => { const v = new DataView(buffer); return JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 20, v.getUint32(12, true)))); };
const hex = (buffer) => Buffer.from(buffer).toString('hex');

const geometry = fill(1000008, 'g');      // a long offset: the JSON's numbers change length when swapped
const first = fill(520468, 'a'), second = fill(302096, 'b'), third = fill(12, 'c');
const base = { asset: { version: '2.0', generator: 'THREE.GLTFExporter' }, buffers: [{ byteLength: 0 }] };
const geometryView = { buffer: 0, byteOffset: 0, byteLength: geometry.length, target: 34962 };
const images = (a, b, c) => [{ mimeType: 'image/png', bufferView: a }, { mimeType: 'image/png', bufferView: b }, { mimeType: 'image/png', bufferView: c }];

// In image order: what the exporter writes when the reads finish in order.
const o1 = geometry.length, o2 = o1 + first.length, o3 = o2 + second.length;
const inOrder = glb({ ...base, bufferViews: [geometryView,
  { buffer: 0, byteOffset: o1, byteLength: first.length },
  { buffer: 0, byteOffset: o2, byteLength: second.length },
  { buffer: 0, byteOffset: o3, byteLength: third.length }], images: images(1, 2, 3) },
  bin(geometry, first, second, third));
// The same model when the second image finished first, then the third, then the first.
const p1 = geometry.length, p2 = p1 + second.length, p3 = p2 + third.length;
const swapped = glb({ ...base, bufferViews: [geometryView,
  { buffer: 0, byteOffset: p1, byteLength: second.length },
  { buffer: 0, byteOffset: p2, byteLength: third.length },
  { buffer: 0, byteOffset: p3, byteLength: first.length }], images: images(3, 1, 2) },
  bin(geometry, second, third, first));

assert.notEqual(hex(swapped), hex(inOrder)); checks++;
const fixed = glbInImageOrder(swapped);
same(hex(fixed), hex(inOrder), 'a swapped export is put back byte for byte in image order');
same(glbInImageOrder(inOrder), inOrder, 'a file already in image order is returned as it came');
same(hex(glbInImageOrder(fixed)), hex(inOrder), 'putting it in order twice changes nothing');
same(asJson(fixed).images.map((image) => image.bufferView), [1, 2, 3], 'each image points at its own bytes, in order');
same(new DataView(fixed).getUint32(8, true), fixed.byteLength, 'the header length is the file length');

// What is not recognised is returned untouched.
const one = glb({ ...base, bufferViews: [geometryView, { buffer: 0, byteOffset: p1, byteLength: second.length }], images: [{ mimeType: 'image/png', bufferView: 1 }] }, bin(geometry, second));
same(glbInImageOrder(one), one, 'one image: nothing to order');
const byUri = glb({ ...base, bufferViews: [geometryView], images: [{ uri: 'a.png' }, { uri: 'b.png' }] }, geometry);
same(glbInImageOrder(byUri), byUri, 'images stored by address: nothing to order');
const shared = glb({ ...base, bufferViews: [geometryView, { buffer: 0, byteOffset: p1, byteLength: second.length }], images: images(1, 1, 1) }, bin(geometry, second));
same(glbInImageOrder(shared), shared, 'images sharing one bufferView: left as they are');
const notGlb = new TextEncoder().encode('{"asset":{"version":"2.0"}}').buffer;
same(glbInImageOrder(notGlb), notGlb, 'a .gltf text file is not a GLB');
same(glbInImageOrder(null), null, 'nothing in, nothing changed');

console.log(`GLB IMAGE ORDER: ${checks} passed, 0 failed`);
