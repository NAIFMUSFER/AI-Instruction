/* A binary glTF (GLB) whose embedded images are stored in image order (task #246).

   three.js 0.160's GLTFExporter writes each image's bytes when the browser finishes
   reading it (canvas.toBlob, then a FileReader), so two textures can land in either
   order: the same model exported twice gave files 4 bytes apart (CI 2026-12-17, visitor
   GLB: images 1 and 2 swapped their bufferViews). The images are written after every
   other bufferView, so this puts that tail back in image order and rewrites the offsets:
   the file a page exports is the same file each time.

   Anything else (no images, one image, an image stored by URI, a layout this does not
   recognise) is returned as it came. */

const GLB_MAGIC = 0x46546c67;   // «glTF»
const JSON_CHUNK = 0x4e4f534a;  // «JSON»
const BIN_CHUNK = 0x004e4942;   // «BIN\0»

const pad4 = (n) => (n + 3) & ~3;

export function glbInImageOrder(glb) {
  if (!(glb instanceof ArrayBuffer) || glb.byteLength < 28) return glb;
  const view = new DataView(glb);
  if (view.getUint32(0, true) !== GLB_MAGIC || view.getUint32(16, true) !== JSON_CHUNK) return glb;
  const jsonLength = view.getUint32(12, true);
  const binHeader = 20 + jsonLength;
  if (binHeader + 8 > glb.byteLength || view.getUint32(binHeader + 4, true) !== BIN_CHUNK) return glb;
  const binLength = view.getUint32(binHeader, true);
  if (binHeader + 8 + binLength > glb.byteLength) return glb;

  let json;
  try { json = JSON.parse(new TextDecoder().decode(new Uint8Array(glb, 20, jsonLength))); }
  catch (_) { return glb; }
  const views = Array.isArray(json.bufferViews) ? json.bufferViews : [];
  const stored = (Array.isArray(json.images) ? json.images : []).filter((image) => Number.isInteger(image && image.bufferView));
  if (stored.length < 2) return glb;

  // The images' bufferViews are the last ones, one per image, each its own.
  const first = views.length - stored.length;
  const used = stored.map((image) => image.bufferView);
  if (new Set(used).size !== used.length || used.some((index) => index < first || index >= views.length)) return glb;
  if (used.every((index, at) => index === first + at)) return glb;
  const tail = views.slice(first);
  const start = Math.min(...tail.map((item) => item.byteOffset));
  const span = tail.reduce((sum, item) => sum + item.byteLength, 0);
  if (tail.some((item) => item.buffer !== 0 || item.byteLength % 4) || start + span > binLength) return glb;

  const bin = new Uint8Array(glb, binHeader + 8, binLength);
  const ordered = new Uint8Array(bin);
  const kept = views.slice(0, first);
  let offset = start;
  for (const image of stored) {
    const item = views[image.bufferView];
    ordered.set(bin.subarray(item.byteOffset, item.byteOffset + item.byteLength), offset);
    kept.push(Object.assign({}, item, { byteOffset: offset }));
    image.bufferView = kept.length - 1;
    offset += item.byteLength;
  }
  json.bufferViews = kept;

  // The same layout the exporter writes: JSON padded with spaces, then the binary chunk.
  const text = new TextEncoder().encode(JSON.stringify(json));
  const textLength = pad4(text.byteLength);
  const total = 12 + 8 + textLength + 8 + binLength;
  const out = new ArrayBuffer(total);
  const head = new DataView(out);
  head.setUint32(0, GLB_MAGIC, true);
  head.setUint32(4, view.getUint32(4, true), true);
  head.setUint32(8, total, true);
  head.setUint32(12, textLength, true);
  head.setUint32(16, JSON_CHUNK, true);
  const bytes = new Uint8Array(out);
  bytes.fill(0x20, 20, 20 + textLength);
  bytes.set(text, 20);
  head.setUint32(20 + textLength, binLength, true);
  head.setUint32(24 + textLength, BIN_CHUNK, true);
  bytes.set(ordered, 28 + textLength);
  return out;
}
