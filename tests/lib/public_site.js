'use strict';
// The shipped site's files for a browser suite's page (Playwright route.fulfill), as Netlify
// serves them: the site's Content-Security-Policy and each file's content type. The bytes are
// sent to the browser, never inspected; tests/remediation/test_audit_ui_source_reads.py says
// why a test never reads the UI's source as text.
const fs = require('fs');
const path = require('path');
const MIME = {'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json',
  '.svg':'image/svg+xml','.jpg':'image/jpeg','.png':'image/png','.webp':'image/webp','.glb':'model/gltf-binary',
  '.woff2':'font/woff2','.usdz':'model/vnd.usdz+zip'};
// The response for a path of the site under pub (public/), or a 404 outside it or for no file.
function publicResponse(pub, pathname, csp) {
  const file = path.resolve(pub, '.' + (pathname === '/' ? '/index.html' : pathname));
  if (!file.startsWith(pub + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) return {status: 404, body: ''};
  return {status: 200, body: fs.readFileSync(file),
    headers: {'content-type': MIME[path.extname(file)] || 'application/octet-stream', 'content-security-policy': csp, 'x-content-type-options': 'nosniff'}};
}
module.exports = {publicResponse};
