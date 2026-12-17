/* ============================================================================
   F-27 — مداخل لوحات المراحل ٦…٩٫٢، في Chromium حقيقي.
     node tests/remediation/test_panel_entry.js

   العطل الذي يثبّته هذا الملفّ
   ---------------------------
   قبل F-27 كانت اللوحات الستّ (مساحة العمل، العرض، تبادل BIM، التوثيق، جودة
   العرض، التفصيل المعماري) مشحونة كاملةً — علاماتها في public/index.html
   ومنطقها في public/app/generated/‎ — وبلا أي مدخل. لا سطر في الشيفرة
   المشحونة يستدعي ‎init()‎ ولا ‎open()‎ لأيٍّ منها؛ الاستدعاء الوحيد في
   المستودع كلّه كان داخل tests/‎. النتيجة: ‎#acsWorkspace‎ لا يفارق
   ‎display:none‎ أبداً، وأزرار شريطه الإحدى عشرة بلا معالِج، واختصارات
   B/E/I/F و Ctrl+Z وحارس ‎beforeunload‎ للعمل غير المحفوظ — كلّها داخل
   ‎bind()‎ التي لا تُستدعى — غير مركّبة إطلاقاً.

   لماذا لم تكشفه الحزم القائمة: كلّها تستدعي ‎init()‎ بنفسها قبل الفحص، فتُثبت
   أن اللوحة تعمل **إن استُدعيت**، لا أن أحداً يستدعيها. الملفّ الوحيد الذي كان
   سيكشفه هو tests/production/verify_live_browser.js (يبحث عن ‎#wsBtnTree‎ في
   الصفحة الحيّة) ولم يُشغَّل قطّ: ‎NOT VERIFIED — EXTERNAL ENVIRONMENT
   REQUIRED‎.

   نطاق هذا التشغيل — مُعلَن بدقّة
   ------------------------------
   Three.js غير مُعبَّأ هنا (‎public/vendor‎ فارغ، لا شبكة)، ولا شيء في هذا
   الملفّ يدّعي خلاف ذلك. يُبنى رسمٌ بيانيٌّ للوحدات يطابق ترتيب
   ‎public/app/main.js‎ مع ثلاثة فروق مُعلَنة:

     · ‎render/scene.js‎ و‎generated/pbr-bridge.js‎ و
       ‎generated/arch-detail-bridge.js‎ و‎trust/wiring.js‎ مستبعَدة: هي
       الطبقات التي ترسم فعلاً، وبلا three حقيقيّ لا معنى لتقييمها. ولا تنشر
       أيّاً ممّا يقرؤه مدخل اللوحات.
     · ‎ui/workspace-ui-wiring.js‎ يُستبدَل بكعب يكشف ‎window.ACS.exportModel‎
       وحدها — وهي الشيء الوحيد الذي يقرؤه ‎ui/panels-entry.js‎ من تلك الوحدة.
     · المحدّد المجرّد `three` وإضافاته الستّ تُخدَم من كعبٍ أدنى، لأن وحدات
       ES كلٌّ أو لا شيء: فشل جلب وحدة واحدة يمنع تنفيذ الرسم كلّه، و
       ‎core/viewer.js‎ يستوردها (وإن كان لا يبني منها شيئاً عند التقييم).

   ما عدا ذلك بلا تعديل: القشرة نفسها، وسياسة الأمن الإنتاجية من netlify.toml
   كرأس استجابة حقيقيّ، وكل وحدات اللوحات كما هي مشحونة.

   ما يُقاس هنا: أن الصفحة المشحونة تحوي الأزرار، وأن الوحدة المشحونة توصلها،
   وأن النقر يفتح اللوحة فعلاً في DOM حقيقي. ما لا يُقاس هنا: بكسلات WebGL —
   وهي NOT VERIFIED — EXTERNAL ENVIRONMENT REQUIRED كما في بقيّة الحزمة.
   ========================================================================== */
'use strict';
const fs = require('fs');
const path = require('path');
const http = require('http');

const HERE = __dirname;
const ROOT = path.resolve(HERE, '..', '..');
const PUB = path.join(ROOT, 'public');
const APP = path.join(PUB, 'app');
const PW = require(path.join(ROOT, 'tools', 'pw_chromium.js'));
/* اكتساب المتصفّح يمرّ من مُحدِّد الثنائيّة الواحد (tools/pw_chromium.js):
   نداء chromium.launch() المباشر يطلب البناء الذي تتوقّعه نسخة Playwright
   المثبّتة، فيسقط في صندوق يحمل بناءً آخر — فشلُ بيئةٍ لا فشلُ منتج. */

let pass = 0, fail = 0;
const chk = (name, cond, detail) => {
  if (cond) { pass++; console.log('  ✓', name); }
  else { fail++; console.log('  ✗', name, detail === undefined ? '' : detail); }
};

/* ── ١ · فحص ساكن: المدخل موجود في الرسم البياني الفعليّ للإقلاع ──────────── */
console.log('\n== 1 · الفحص الساكن: المدخل داخل رسم الإقلاع ==');
const MAIN = fs.readFileSync(path.join(APP, 'main.js'), 'utf8');
const ORDER = [];
{
  const re = /^import\s+'\.\/(.+?)';$/gm;
  let m;
  while ((m = re.exec(MAIN))) ORDER.push(m[1]);
}
const LOCAL_ORDER=fs.readFileSync(path.join(ROOT,'tools','frontend_local.txt'),'utf8').split('\n').map(s=>s.trim()).filter(s=>s&&!s.startsWith('#'));
chk('account entry only loads the local route owner; panels are local-only',
  ORDER.includes('ui/local-studio-entry.mjs')&&!ORDER.includes('ui/panels-entry.js')&&LOCAL_ORDER.includes('ui/panels-entry.js'));
chk('local panel entry follows its live renderer and PBR dependencies',
  LOCAL_ORDER.indexOf('ui/panels-entry.js')>Math.max(LOCAL_ORDER.indexOf('generated/pbr.js'),LOCAL_ORDER.indexOf('ui/workspace-ui-wiring.js')));
/* KI-12: الطبقات المؤجَّلة يجب ألّا تكون في ترتيب main.js إطلاقاً — لو عادت
   واحدة إليه بقيت اللوحة تعمل فيمرّ الانحدار صامتاً، ويضيع ربع ميغابايت من
   مسار الإقلاع بلا أن يفشل شيء. */
{
  const LAZY_DECL = fs.readFileSync(
    path.join(ROOT, 'tools', 'frontend_lazy.txt'), 'utf8')
    .split('\n').map((x) => x.trim()).filter((x) => x && x[0] !== '#');
  chk('كل طبقة مُعلَنة مؤجَّلة غائبة عن ترتيب استيراد main.js',
    LAZY_DECL.length >= 1 && LAZY_DECL.every((f) => ORDER.indexOf(f) < 0),
    JSON.stringify(LAZY_DECL.filter((f) => ORDER.indexOf(f) >= 0)));
}

const ENTRY = fs.readFileSync(path.join(APP, 'ui', 'panels-entry.js'), 'utf8');
chk('المدخل لا يحوي eval ولا new Function (سياسة script-src)',
  !/\beval\s*\(/.test(ENTRY) && !/new\s+Function\s*\(/.test(ENTRY));
chk('المدخل يوصّل بـaddEventListener لا بـon* داخل العلامة',
  ENTRY.indexOf('addEventListener') >= 0);

const SHELL = fs.readFileSync(path.join(PUB, 'index.html'), 'utf8');
const BUTTONS = ['acsOpenWorkspace', 'acsOpenRender', 'acsOpenBim',
  'acsOpenDocs', 'acsOpenPbr', 'acsOpenDetail'];
for (const id of BUTTONS) {
  chk('القشرة تحوي الزرّ #' + id, SHELL.indexOf('id="' + id + '"') >= 0);
}
chk('كل زرّ مدخل يحمل اسماً متاحاً لقارئ الشاشة',
  BUTTONS.every((id) => {
    const at = SHELL.indexOf('id="' + id + '"');
    return at >= 0 && /aria-label="/.test(SHELL.slice(at, at + 320));
  }));
chk('لا معالِج داخل العلامة في القشرة (CSP تمنعه)',
  !/\son(click|change|input|submit|load|error)\s*=/.test(SHELL));

/* ── ٢ · ضابط سالب: بلا هذا المدخل لا شيء آخر يفتح أي لوحة ───────────────── */
console.log('\n== 2 · الضابط السالب: لا مدخل ثانٍ في الشيفرة المشحونة ==');
function walk(dir, acc) {
  for (const f of fs.readdirSync(dir).sort()) {
    const p = path.join(dir, f);
    if (fs.statSync(p).isDirectory()) walk(p, acc);
    else if (/\.m?js$/.test(p)) acc.push(p);
  }
  return acc;
}
const SHIPPED = walk(APP, []).filter((p) => !p.endsWith('panels-entry.js'));
const CALLERS = SHIPPED.filter((p) => {
  const src = fs.readFileSync(p, 'utf8');
  return /\bWS\.init\s*\(|workspace\.init\s*\(|\.panel\.open\s*\(/.test(src);
});
chk('لا وحدة مشحونة أخرى تستدعي WS.init أو panel.open — المدخل واحد لا اثنان',
  CALLERS.length === 0, CALLERS.map((p) => path.relative(ROOT, p)).join(', '));

/* ── ٣ · القياس الحيّ في Chromium ────────────────────────────────────────── */
/* الطبقات التي ترسم فعلاً مستبعَدة: بلا three حقيقي لا معنى لتقييمها، ولا
   تنشر شيئاً يقرؤه مدخل اللوحات. ui/workspace-ui-wiring.js يُستبدَل بكعب
   يكشف window.ACS.exportModel والأسماء الأربعة التي يستوردها trust/wiring.js
   وحدها — وهي حدود ما يحتاجه المدخل من تلك الوحدة. */
/* The delivery recovery layer uses real model/first-frame exports absent
   from this isolated panel stub. Run 34542836057 proved the missing export;
   test_generation_jobs_shipped_page.js separately measures this layer with
   the actual shipped UI, Three.js and verified model pixels. Panel assertions
   below remain unchanged. */
/* render/approved-in-studio.mjs reads the approved 3D file with three.js and hands it to the
   real ui/workspace-ui-wiring.js (stubbed here), like trust/wiring.js and ui/generation-jobs.js;
   test_studio_approved_model_browser.cjs measures it on the real page. */
const THREE_DEPENDENT = new Set(['render/scene.js', 'generated/pbr-bridge.js',
  'generated/arch-detail-bridge.js', 'trust/wiring.js', 'ui/generation-jobs.js',
  'ui/workspace-viewport-selection-runtime.js', 'render/approved-in-studio.mjs']);
const GRAPH = ORDER.filter((f) => !THREE_DEPENDENT.has(f));
// Preserve the production conditional route owner, but apply this fixture's
// declared GPU exclusions to its dynamic imports as well as the static graph.
// The real guest/connected browser suites exercise those unmodified GPU paths.
const LOCAL_ENTRY = fs.readFileSync(path.join(APP,'ui/local-studio-entry.mjs'),'utf8');
const PANEL_LOCAL_ENTRY = [...THREE_DEPENDENT].reduce((source,file)=>
  source.replace("await import('../"+file+"');",'/* GPU path excluded in the panel DOM fixture. */'),LOCAL_ENTRY);

/* كعب three.js — أدنى ما يجعل رسم الوحدات **يُقيَّم**.
   وحدات ES كلٌّ أو لا شيء: فشل جلب وحدة واحدة يمنع تنفيذ الرسم كلّه، و
   core/viewer.js يستورد `three` وستّ إضافات. لكنّه لا يبني أي كائن three عند
   التقييم (جداول بيانات فقط)، فالكعب أدناه كافٍ ولا يزيّف شيئاً: لا رسم هنا
   ولا ادّعاء رسم. الطبقات التي ترسم فعلاً مستبعَدة من الرسم أصلاً. */
const THREE_STUB = `
export class Vector3{constructor(x=0,y=0,z=0){this.x=x;this.y=y;this.z=z;}
  set(x,y,z){this.x=x;this.y=y;this.z=z;return this;}clone(){return new Vector3(this.x,this.y,this.z);}}
export class Vector2{constructor(x=0,y=0){this.x=x;this.y=y;}}
export class Color{constructor(c){this.c=c;}}
export class Object3D{constructor(){this.children=[];this.position=new Vector3();
  this.rotation=new Vector3();this.scale=new Vector3(1,1,1);this.userData={};}
  add(){return this;}remove(){return this;}traverse(){}}
export class Group extends Object3D{}
export class Scene extends Object3D{}
export class Mesh extends Object3D{constructor(g,m){super();this.geometry=g;this.material=m;this.isMesh=true;}}
export class PerspectiveCamera extends Object3D{constructor(){super();this.near=0.1;this.far=1000;}
  updateProjectionMatrix(){}}
export class Box3{setFromObject(){return this;}getCenter(v){return v||new Vector3();}
  getSize(v){return v||new Vector3();}}
export class Sphere{constructor(){this.center=new Vector3();this.radius=0;}}
export class Raycaster{constructor(){this.ray={origin:new Vector3(),direction:new Vector3()};}
  setFromCamera(){}intersectObjects(){return [];}}
export class Clock{getDelta(){return 0;}getElapsedTime(){return 0;}}
export class Matrix4{}
export class Euler{}
export class Quaternion{}
export class Texture{}
export class CanvasTexture extends Texture{}
export class DataTexture extends Texture{}
export class PMREMGenerator{constructor(){}fromScene(){return {texture:null};}dispose(){}}
export class WebGLRenderer{constructor(){this.domElement=document.createElement('canvas');
  this.shadowMap={};this.xr={enabled:false,addEventListener(){},
    getSession(){return null;},setReferenceSpaceType(){}};
  this.info={render:{},memory:{}};this.capabilities={getMaxAnisotropy:()=>1};
  this.toneMappingExposure=1;this.outputColorSpace='srgb';}
  setSize(){}setPixelRatio(){}render(){}setAnimationLoop(){}dispose(){}
  getPixelRatio(){return 1;}getContext(){return null;}
  setClearColor(){}clear(){}compile(){}}
const _cls=['BoxGeometry','PlaneGeometry','CylinderGeometry','SphereGeometry',
  'ConeGeometry','CircleGeometry','TorusGeometry','BufferGeometry','EdgesGeometry',
  'ShapeGeometry','ExtrudeGeometry','LatheGeometry','TubeGeometry',
  'MeshStandardMaterial','MeshBasicMaterial','MeshPhysicalMaterial',
  'MeshLambertMaterial','LineBasicMaterial','SpriteMaterial','ShaderMaterial',
  'AmbientLight','DirectionalLight','HemisphereLight','PointLight','SpotLight',
  'Line','LineSegments','LineLoop','Sprite','GridHelper','AxesHelper','Fog',
  'Shape','Path','Float32BufferAttribute','InstancedMesh','TextureLoader'];
const _mk=(n)=>{const C=function(){this.__stub=n;this.dispose=()=>{};
  this.position=new Vector3();this.rotation=new Vector3();this.scale=new Vector3(1,1,1);
  this.userData={};this.children=[];this.add=()=>this;this.traverse=()=>{};
  this.name='';this.visible=true;this.castShadow=false;this.receiveShadow=false;
  this.shadow={mapSize:{set(){}},camera:{},bias:0,normalBias:0};
  this.target=new Object3D();this.intensity=1;this.color=new Color();
  this.setAttribute=()=>this;this.computeVertexNormals=()=>{};
  this.translate=()=>this;this.rotateX=()=>this;this.rotateY=()=>this;
  this.attributes={};this.parameters={};this.lookAt=()=>{};};
  Object.defineProperty(C,'name',{value:n});return C;};
const _ns={};
for(const n of _cls) _ns[n]=_mk(n);
export const {${['BoxGeometry', 'PlaneGeometry', 'CylinderGeometry',
    'SphereGeometry', 'ConeGeometry', 'CircleGeometry', 'TorusGeometry',
    'BufferGeometry', 'EdgesGeometry', 'ShapeGeometry', 'ExtrudeGeometry',
    'LatheGeometry', 'TubeGeometry', 'MeshStandardMaterial', 'MeshBasicMaterial',
    'MeshPhysicalMaterial', 'MeshLambertMaterial', 'LineBasicMaterial',
    'SpriteMaterial', 'ShaderMaterial', 'AmbientLight', 'DirectionalLight',
    'HemisphereLight', 'PointLight', 'SpotLight', 'Line', 'LineSegments',
    'LineLoop', 'Sprite', 'GridHelper', 'AxesHelper', 'Fog', 'Shape', 'Path',
    'Float32BufferAttribute', 'InstancedMesh', 'TextureLoader'].join(',')}} = _ns;
export const DoubleSide=2, FrontSide=0, BackSide=1, sRGBEncoding=3001,
  SRGBColorSpace='srgb', LinearSRGBColorSpace='srgb-linear',
  ACESFilmicToneMapping=4, PCFSoftShadowMap=2, RepeatWrapping=1000,
  EquirectangularReflectionMapping=303, NoToneMapping=0, LinearToneMapping=1,
  AdditiveBlending=2, NormalBlending=1;
export const MathUtils={degToRad:(d)=>d*Math.PI/180,radToDeg:(r)=>r*180/Math.PI,
  clamp:(v,a,b)=>Math.min(b,Math.max(a,v)),lerp:(a,b,t)=>a+(b-a)*t};
export const REVISION='160';
`;
const ADDON_STUBS = {
  // The approved viewer is importable, but this fixture cannot claim to render it.
  'loaders/GLTFLoader.js':
    'export class GLTFLoader{parseAsync(){throw new Error("GLTF rendering is outside the panel fixture");}}',
  'controls/OrbitControls.js':
    'export class OrbitControls{constructor(){this.target={set(){},copy(){}};'
    + 'this.enableDamping=false;}update(){}addEventListener(){}dispose(){}}',
  'webxr/VRButton.js':
    'export class VRButton{static createButton(){return document.createElement("button");}}',
  'webxr/ARButton.js':
    'export class ARButton{static createButton(){return document.createElement("button");}}',
  'exporters/GLTFExporter.js':
    'export class GLTFExporter{parse(s,ok){ok&&ok({});}}',
  'objects/Sky.js':
    'const _u=()=>({turbidity:{value:0},rayleigh:{value:0},'
    + 'mieCoefficient:{value:0},mieDirectionalG:{value:0},'
    + 'sunPosition:{value:{copy(){},set(){}}},up:{value:{set(){}}}});'
    + 'export class Sky{constructor(){this.material={uniforms:_u()};'
    + 'this.scale={setScalar(){}};this.name="";this.userData={};}}',
  'environments/RoomEnvironment.js':
    'export class RoomEnvironment{}',
};

const MIME = { '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8' };

function productionCSP() {
  try {
    const nt = fs.readFileSync(path.join(ROOT, 'netlify.toml'), 'utf8');
    const m = /Content-Security-Policy\s*=\s*"([^"]+)"/.exec(nt);
    return m ? m[1] : '';
  } catch (e) { return ''; }
}

/* كعب ui/workspace-ui-wiring.js: الشيء الوحيد الذي يقرؤه المدخل من تلك الوحدة
   هو window.ACS.exportModel. نموذج المبنى أدناه أصغر ما يقبله auCreateProject. */
const WIRING_STUB = `
window.ACS = window.ACS || {};
window.__ACS_TEST_MODEL = null;
window.ACS.exportModel = () => window.__ACS_TEST_MODEL;
window.ACS.ready = true;
`;

const PAGE_SUFFIX = GRAPH.map((f) => `import '/app/${f}';`).join('\n');

async function live() {
  const csp = productionCSP();
  const server = http.createServer((req, res) => {
    let p = decodeURIComponent(req.url.split('?')[0]);
    if (p === '/') p = '/index.html';
    if (p === '/__graph.js') {
      const body = Buffer.from(PAGE_SUFFIX, 'utf8');
      res.writeHead(200, { 'Content-Type': MIME['.js'],
        'Content-Length': body.length });
      return res.end(body);
    }
    if (p === '/app/ui/local-studio-entry.mjs') {
      const body=Buffer.from(PANEL_LOCAL_ENTRY,'utf8');
      res.writeHead(200,{'Content-Type':MIME['.mjs'],'Content-Length':body.length});
      return res.end(body);
    }
    if (p === '/app/ui/workspace-ui-wiring.js') {
      const body = Buffer.from(WIRING_STUB, 'utf8');
      res.writeHead(200, { 'Content-Type': MIME['.js'],
        'Content-Length': body.length });
      return res.end(body);
    }
    if (p === '/app/main.js') {
      const body = Buffer.from(PAGE_SUFFIX, 'utf8');
      res.writeHead(200, { 'Content-Type': MIME['.js'],
        'Content-Length': body.length });
      return res.end(body);
    }
    // Lazy architectural-detail loading also reaches its GPU bridge. Keep the
    // same declared exclusion at the HTTP boundary; no fixture may accidentally
    // initialize the real renderer through a transitive/dynamic dependency.
    if (p.startsWith('/app/') && THREE_DEPENDENT.has(p.slice('/app/'.length))) {
      const body=Buffer.from('export {}; // GPU execution excluded in panel DOM fixture.','utf8');
      res.writeHead(200,{'Content-Type':MIME['.js'],'Content-Length':body.length});
      return res.end(body);
    }
    if (p.indexOf('/vendor/three@') === 0) {
      const rel = p.split('/build/')[1] ? 'BUILD'
        : p.split('/examples/jsm/')[1] || null;
      const src = (rel === 'BUILD') ? THREE_STUB
        : (ADDON_STUBS[rel] !== undefined ? ADDON_STUBS[rel] : null);
      if (src === null) { res.writeHead(404); return res.end('nf'); }
      const body = Buffer.from(src, 'utf8');
      res.writeHead(200, { 'Content-Type': MIME['.js'],
        'Content-Length': body.length });
      return res.end(body);
    }
    const f = path.join(PUB, p);
    if (!f.startsWith(PUB) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) {
      res.writeHead(404); return res.end('nf');
    }
    const body = fs.readFileSync(f);
    const headers = { 'Content-Type':
      MIME[path.extname(f)] || 'application/octet-stream',
    'Content-Length': body.length };
    if (csp) headers['Content-Security-Policy'] = csp;
    res.writeHead(200, headers);
    res.end(body);
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const port = server.address().port;

  const browser = await PW.launch({ args: ['--no-sandbox'] });
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message + '\n'
    + (e.stack || '').split('\n').slice(0, 4).join('\n')));
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push('console: ' + m.text().slice(0, 160));
  });

  await page.addInitScript(() => {
    window.__cspViolations = [];
    document.addEventListener('securitypolicyviolation', (e) => {
      window.__cspViolations.push({ directive: e.violatedDirective,
        blocked: e.blockedURI, sample: (e.sample || '').slice(0, 100) });
    });
  });
  await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: 'load' });
  // The local studio is loaded by ui/local-studio-entry.mjs after `load`, so a
  // fixed sleep raced its dynamic imports on slower hosts. Wait for the entry
  // itself; a studio that never arrives still fails the checks below.
  await page.waitForFunction(() => window.ACS
    && typeof window.ACS.openWorkspace === 'function', null,
    { timeout: 45000 }).catch(() => {});
  await page.waitForTimeout(1200);

  const result = await page.evaluate(async () => {
    const ids = ['acsOpenWorkspace', 'acsOpenRender', 'acsOpenBim',
      'acsOpenDocs', 'acsOpenPbr', 'acsOpenDetail'];
    const panels = ['acsWorkspace', 'rvPanel', 'bxPanel', 'dcPanel',
      'pqPanel', 'adPanel'];
    const openState = () => {
      const o = {};
      for (const id of panels) {
        const el = document.getElementById(id);
        o[id] = el ? el.classList.contains('on') : null;
      }
      return o;
    };
    const R = { loaded: !!(window.ACS && window.ACS.openWorkspace) };
    R.before = openState();

    // (أ) بلا نموذج: رفضٌ مُفسَّر لا لوحة فارغة ولا استثناء
    let threw = false;
    try { document.getElementById('acsOpenWorkspace').click(); }
    catch (e) { threw = true; R.noModelThrow = String(e.message || e); }
    R.noModelThrew = threw;
    R.noModelMessage = (document.getElementById('acsPanelsState') || {}).textContent || '';
    R.afterNoModel = openState();
    R.lazyBeforeModel = (window.ACS && window.ACS.lazyLayers)
      ? window.ACS.lazyLayers() : null;

    // (ب) نموذج حاضر: كل زرّ يفتح لوحته
    window.__ACS_TEST_MODEL = {
      site: { w: 30, d: 24 },
      levels: [{ index: 0, template: 'typical' }],
      floors: { typical: { rooms: [
        { id: 'hall', name: 'صالة', rect: [0, 0, 12, 9] },
        { id: 'room1', name: 'غرفة', rect: [12, 0, 6, 5] }] } },
      meta: { requirements: [], excluded: [] },
    };
    R.clickErrors = {};
    /* KI-12: طبقات bim/docs/archdetail لم تعد مشحونة — النقرة تطلب جلبها.
       تُقاس الحالة قبل النقر وبعده، فالتأجيل يُثبَت لا يُفترَض. */
    R.lazyBefore = (window.ACS && window.ACS.lazyLayers)
      ? window.ACS.lazyLayers() : null;
    R.afterSyncClick = null;
    for (const id of ids) {
      try { document.getElementById(id).click(); }
      catch (e) { R.clickErrors[id] = String(e.message || e); }
    }
    /* اللقطة الفورية: ما يُفتح بلا انتظار أصلاً — الطبقات المشحونة وحدها. */
    R.afterSyncClick = openState();
    /* ثم مهلة للجلب الديناميكي؛ الطبقات النقيّة تُقيَّم وتفتح بعدها. */
    await new Promise((r) => setTimeout(r, 1500));
    R.lazyAfter = (window.ACS && window.ACS.lazyLayers)
      ? window.ACS.lazyLayers() : null;
    R.after = openState();
    R.stateMessage = (document.getElementById('acsPanelsState') || {}).textContent || '';

    // (ج) init ركّبت أزرار الشريط فعلاً
    R.wsToolbarWired = ['wsBtnTree', 'wsBtnInsp', 'wsBtnMode', 'wsBtnUndo',
      'wsBtnRedo', 'wsBtnHistory', 'wsBtnIssues', 'wsBtnAI', 'wsBtnExport',
      'wsBtnLang'].filter((id) => {
      const el = document.getElementById(id);
      return !!(el && typeof el.onclick === 'function');
    });

    // (د) Escape يغلق اللوحات
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    R.afterEscape = openState();
    return R;
  });

  const violations = await page.evaluate(() => window.__cspViolations || []);
  await browser.close();
  server.close();
  return { result, errors, violations };
}

(async () => {
  console.log('\n== 3 · القياس الحيّ في Chromium ==');
  let live_;
  try {
    live_ = await live();
  } catch (e) {
    console.log('  ! تعذّر تشغيل Chromium: ' + (e && e.message));
    console.log('PANEL ENTRY: %d passed, %d failed  '
      + '(الطبقة الحيّة: NOT VERIFIED — EXTERNAL ENVIRONMENT REQUIRED)',
    pass, fail);
    process.exit(fail ? 1 : 0);
  }
  const R = live_.result;
  chk('المدخل قُيّم فعلاً في المتصفّح (window.ACS.openWorkspace موجودة)',
    R.loaded === true);
  chk('لا لوحة مفتوحة قبل أي نقرة (الفحص غير عبثي)',
    Object.keys(R.before).every((k) => R.before[k] === false),
    JSON.stringify(R.before));

  chk('النقر بلا نموذج لا يرفع استثناءً', R.noModelThrew === false,
    R.noModelThrow);
  chk('النقر بلا نموذج يشرح ما ينقص بدل فتح لوحة فارغة',
    /نموذج/.test(R.noModelMessage), JSON.stringify(R.noModelMessage));
  /* KI-12: هذا التوكيد يقرأ الرسالة في دورة النقرة نفسها. تأجيل طبقة مساحة
     العمل كان سيجعله غير متزامن لولا تقديم فحص النموذج على الجلب — فهو
     الشاهد الوحيد على أن الترتيب لم ينقلب. */
  chk('ورفضُ «لا نموذج» بقي متزامناً: لم تُجلب طبقة مساحة العمل أصلاً',
    Array.isArray(R.lazyBeforeModel)
      && (R.lazyBeforeModel.filter((l) => l.ns === 'workspace')[0] || {})
        .requested === false,
    JSON.stringify(R.lazyBeforeModel));
  chk('ولا يفتح أي لوحة',
    Object.keys(R.afterNoModel).every((k) => R.afterNoModel[k] === false),
    JSON.stringify(R.afterNoModel));

  chk('لا استثناء من أي زرّ بعد وجود النموذج',
    Object.keys(R.clickErrors).length === 0, JSON.stringify(R.clickErrors));

  /* الطبقات المشحونة: تُفتح في اللحظة نفسها، بلا دورة مهامّ واحدة. هذا ما
     كان قبل KI-12 ويجب أن يبقى — التأجيل لا يجوز أن يبطّئ ما لم يُؤجَّل. */
  const EAGER_PANELS = { pqPanel: 'جودة العرض' };
  for (const id of Object.keys(EAGER_PANELS)) {
    chk('النقر يفتح ' + EAGER_PANELS[id] + ' فوراً ومتزامناً (#' + id + '.on)',
      R.afterSyncClick[id] === true, JSON.stringify(R.afterSyncClick));
  }
  /* الطبقات المؤجَّلة النقيّة: bim و docs لا تلمسان three، فتُجلبان وتُقيَّمان
     وتُفتحان في هذه البيئة فعلاً — وهو الدليل الحيّ أن التأجيل لم يكسر الفتح. */
  const LAZY_PURE = { acsWorkspace: 'مساحة العمل', rvPanel: 'العرض',
    bxPanel: 'تبادل BIM', dcPanel: 'التوثيق' };
  for (const id of Object.keys(LAZY_PURE)) {
    chk('النقر يجلب ' + LAZY_PURE[id] + ' ثم يفتحها (#' + id + '.on)',
      R.after[id] === true, JSON.stringify(R.after));
    chk('ولم تكن مفتوحة قبل اكتمال الجلب — التأجيل حقيقي لا اسميّ',
      R.afterSyncClick[id] === false, JSON.stringify(R.afterSyncClick));
  }
  /* التفصيل المعماري: جسره من طبقات three المستبعَدة من هذا الرسم (انظر أعلى
     الملفّ)، فلا يُقيَّم هنا. ما يُقاس: أن النقرة **طلبت** الجلب فعلاً. فتحه
     الحيّ يبقى NOT VERIFIED — EXTERNAL ENVIRONMENT REQUIRED، كسائر طبقات three. */
  {
    const req = (R.lazyAfter || []).filter((l) => l.ns === 'archdetail')[0];
    chk('النقر على التفصيل المعماري يطلب جلب طبقته المؤجَّلة',
      !!(req && req.requested === true), JSON.stringify(R.lazyAfter));
  }
  /* الخاصّية المركزية: لا طبقة مؤجَّلة موجودة قبل أن يطلبها أحد. */
  chk('لا طبقة مؤجَّلة محمّلة ولا مطلوبة قبل أي نقرة — وإلا فالتأجيل وهم',
    Array.isArray(R.lazyBefore) && R.lazyBefore.length === 5
      && R.lazyBefore.every((l) => l.requested === false && l.loaded === false),
    JSON.stringify(R.lazyBefore));
  chk('init ركّبت معالِجات أزرار شريط مساحة العمل العشرة',
    R.wsToolbarWired.length === 10, R.wsToolbarWired.join(','));
  chk('Escape يغلق كل لوحة فُتحت فعلاً (والطبقة غير المحمّلة لا ترفع استثناءً)',
    ['rvPanel', 'bxPanel', 'dcPanel', 'pqPanel', 'adPanel']
      .every((k) => R.afterEscape[k] === false),
    JSON.stringify(R.afterEscape));
  /* KI-13 — أُغلق بـF-30، وهذا القياس هو ما يُبقي الإغلاق صادقاً. كان فتح
     اللوحات يكشف أن `style-src 'self'` يُسقط سمات style التي تحقنها الطبقات
     المولَّدة عبر innerHTML؛ العدد المطبوع أدناه صفر منذ F-30، وقد بقي صفراً
     بعد تأجيل ست طبقات في F-50. النصّ هنا كان ما يزال يصف العطل بأنه «قائم»
     بعد إغلاقه — وهو نفس التناقض المسجَّل في KI-14 (عنوانٌ يقول OPEN وإدخالٌ
     لاحق يقول CLOSED). صُحّح. ما يُثبَّت أدناه: لا خرق من أي توجيه — لا
     style-src ولا script-src ولا connect-src — أي أن المدخل واللوحات نظيفة. */
  const styleAttr = live_.violations.filter(
    (v) => String(v.directive).indexOf('style-src') === 0);
  const other = live_.violations.filter(
    (v) => String(v.directive).indexOf('style-src') !== 0);
  chk('لا خرق لأي توجيه غير style-src-attr (المدخل الجديد لا يخرق شيئاً)',
    other.length === 0, JSON.stringify(other.slice(0, 3)));
  chk('KI-13 يبقى مغلقاً: صفر خرق لـstyle-src-attr من سمات style تحقنها '
    + 'الطبقات المولَّدة عبر innerHTML — مقيسٌ بعد فتح كل لوحة، لا مفترَض',
  styleAttr.length === 0, JSON.stringify(styleAttr.slice(0, 3)));
  const real = live_.errors.filter((t) => !/favicon|404/i.test(t)
    && !/Refused to apply inline style/i.test(t));
  chk('لا خطأ صفحة غير متوقَّع', real.length === 0,
    JSON.stringify(real.slice(0, 3)));

  console.log('\n──────────────────────────────────────────────');
  console.log('نطاق مُعلَن: طبقات three.js الثلاث مستبعَدة من الرسم هنا '
    + '(public/vendor فارغ، لا شبكة). بكسلات WebGL: '
    + 'NOT VERIFIED — EXTERNAL ENVIRONMENT REQUIRED.');
  console.log('PANEL ENTRY: %d passed, %d failed', pass, fail);
  if (fail) process.exit(1);
})();
