/* ============================================================================
   tests/lib/app_source.js — مصدر واحد لقراءة شيفرة الواجهة بعد التفكيك (F-09).

   قبل F-09 كانت كل أداة واختبار يقرآن public/index.html نصّاً ويبحثان فيه. بعد
   التفكيك صار التطبيق ملفّات تحت public/app/، والصفحة قشرة. هذه الوحدة هي
   الطبقة الوحيدة التي تعرف ذلك، فلا تتكرّر معرفة التخطيط في خمسين موضعاً.

     shell()        نصّ public/index.html (القشرة: بنية + خريطة استيراد فقط)
     modules()      خريطة: مسار نسبي تحت public/app → نصّ الملفّ
     appText()      كل شيفرة التطبيق موصولة (للبحث النصّي الذي كان يجري على الصفحة)
     pageText()     القشرة + شيفرة التطبيق — بديل مطابق دلالياً لِما كان `page`
     nodeBundle()   الطبقات النقيّة بلا import/export لتشغيلها في نطاق Node واحد

   الفصل مقصود: البحث عن علامة في العلامة (DOM) يستعمل shell()، والبحث عن رمز
   في الشيفرة يستعمل appText(). خلطهما هو ما جعل الملفّ الواحد يبدو مقبولاً.
   ============================================================================ */
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..', '..');
const PUB = path.join(ROOT, 'public');
const APP = path.join(PUB, 'app');

/* ترتيب التحميل الحقيقي — نفس ترتيب الاستيراد في public/app/main.js، وهو نفس
   ترتيب المقاطع في الصفحة قبل التفكيك. أي بحث نصّي يعتمد على الترتيب يبقى صحيحاً. */
function order() {
  const main = fs.readFileSync(path.join(APP, 'main.js'), 'utf8');
  const out = [];
  const re = /^import\s+'\.\/(.+?)';$/gm;
  let m;
  while ((m = re.exec(main))) out.push(m[1]);
  return out;
}

/* الوحدات المؤجَّلة (KI-12): مُعلَنة في tools/frontend_lazy.txt، لا يستوردها
   main.js، وتُجلَب بـimport() من ui/panels-entry.js. تُقرأ من الملفّ المُعلَن
   لا من قائمة هنا، فلا يتفرّع مصدران للحقيقة. */
function lazyOrder() {
  const txt = fs.readFileSync(path.join(ROOT, 'tools', 'frontend_lazy.txt'),
                              'utf8');
  return txt.split('\n').map(s => s.trim())
    .filter(s => s && s[0] !== '#');
}

/* ترتيب التقييم الكامل: المشحون أوّلاً بترتيب main.js، ثم المؤجَّل بترتيبه
   المُعلَن. أي حافّة استيراد صالحة تشير إلى الوراء في هذا الترتيب. */
function localOrder() {
  return fs.readFileSync(path.join(ROOT,'tools','frontend_local.txt'),'utf8').split('\n').map(s=>s.trim()).filter(s=>s&&!s.startsWith('#'));
}
// These modules belong to the local route but run only from its recovery
// catch branch. The module-graph gate checks this exact declaration against
// the actual dynamic imports; successful WebGL boot must not fetch them.
// Fetched by the studio after its building is furnished, never on the way to opening it: the soft
// light of a resting view (window.ACS.studioRoute.light, owner 2026-12-23).
const LOCAL_LATER = Object.freeze(['render/realism.mjs', 'render/room-volume.mjs', 'render/studio-light.mjs']);
const LOCAL_FALLBACK = Object.freeze([
  'trust/guest-draft-store.mjs',
  'render/guest-software-view.mjs',
  'ui/guest-software-studio.mjs'
]);
/* The 3D viewer route (review 2026-11-30, #22): tools/frontend_viewer.txt, loaded
   with import() by ui/connected-workspace.mjs when 3D is opened. It precedes the
   local route in the evaluation order: the local route imports frame-bounds. */
function viewerOrder() {
  return fs.readFileSync(path.join(ROOT,'tools','frontend_viewer.txt'),'utf8').split('\n').map(s=>s.trim()).filter(s=>s&&!s.startsWith('#'));
}
/* The list «فهمنا من وصفك»: tools/frontend_reading.txt, fetched with import() by
   ui/design-start.mjs only where the server reads descriptions. */
function readingOrder() {
  return fs.readFileSync(path.join(ROOT,'tools','frontend_reading.txt'),'utf8').split('\n').map(s=>s.trim()).filter(s=>s&&!s.startsWith('#'));
}
/* A module declared by two routes (the staging: the 3D viewer route and the local
   route, launch round 3 L3-8) is evaluated once, where it first loads. */
function fullOrder() {
  return [...new Set(order().concat(readingOrder(),viewerOrder(),localOrder(),lazyOrder()))];
}

/* الطبقات النقيّة: لا DOM ولا Three ولا window — تعمل في Node كما كانت تعمل
   حين استخرجها tests/phase3/lib/extract_browser_bundle.js من الصفحة. */
const PURE = ['core/stairs.mjs', 'core/context-details.mjs', 'core/viewer.js', 'core/standards.js', 'core/disciplines.js'];

/* سجلّا الأوراق اللذان يستوردهما public/app/main.js أوّلاً: __ACS_SHARED
   (الأسماء التي تُكتَب عبر حدود الوحدات) و __ACS_LATE (الإحالات الأمامية).
   في نطاق Node الواحد يجب أن يوجد الاثنان قبل أي مقطع، تماماً كما في الصفحة.
   لا يُصطنعان ككائنين فارغين: يُقرآن من ملفّيهما الحقيقيّين، فيبقى مجموع
   المفاتيح ومنعُ التوسعة (Object.seal) كما هو في المتصفّح، ونشرُ اسم غير
   مسجَّل يظهر بدل أن يمرّ صامتاً. */
const REGISTRIES = ['shared-state.js', 'late-bindings.js'];

function shell() {
  return fs.readFileSync(path.join(PUB, 'index.html'), 'utf8');
}

function walk(dir, acc, base) {
  for (const f of fs.readdirSync(dir).sort()) {
    const p = path.join(dir, f);
    if (fs.statSync(p).isDirectory()) walk(p, acc, base);
    else if (/\.m?js$/.test(p)) acc[path.relative(base, p).replace(/\\/g, '/')] =
      fs.readFileSync(p, 'utf8');
  }
  return acc;
}

function modules() {
  return walk(APP, {}, APP);
}

function appText() {
  const mods = modules();
  const seq = order().filter(f => mods[f]);
  const rest = Object.keys(mods).filter(f => seq.indexOf(f) < 0).sort();
  return seq.concat(rest).map(f => '/* ==== public/app/' + f + ' ==== */\n'
                                   + mods[f]).join('\n');
}

function pageText() {
  return shell() + '\n' + appText();
}

/* يزيل جُمل import/export من نصّ وحدة فيعود المقطع إلى نطاق واحد كما كان.
   الإزالة سطريّة على الشكل القانونيّ الذي يكتبه tools/frontend_split.js وحده،
   ويُتحقَّق منها: أي جملة import/export متبقّية تُرفَع خطأً بدل أن تمرّ صامتة.
   `export const/function/…` (وهو شكل سجلّي الأوراق وحدهما) يفقد الكلمة
   المفتاحية فقط: التصريح نفسه يبقى حرفاً بحرف في النطاق الواحد. */
function stripModuleSyntax(src, label) {
  const out = src
    .replace(/^import\s*\{[^}]*\}\s*from\s*'[^']*';\s*$/gm, '')
    .replace(/^import\s+\*\s+as\s+\w+\s+from\s*'[^']*';\s*$/gm, '')
    .replace(/^import\s*\{[^}]*\}\s*from\s*"[^"]*";\s*$/gm, '')
    .replace(/^import\s+'[^']*';\s*$/gm, '')
    .replace(/^export\s*\{[^}]*\};\s*$/gm, '')
    .replace(/^export\s+(?=(?:const|let|var|function|class|async)\b)/gm, '');
  const left = /^(import|export)\s/m.exec(out);
  if (left) throw new Error('unstripped module syntax in ' + label + ': '
                            + out.slice(left.index, left.index + 90));
  return out;
}

/* نصّ السجلّين مجرّداً من جُمل الوحدات — يتصدّر كل حزمة Node. */
function registryPrelude(mods) {
  const m = mods || modules();
  return REGISTRIES.map(f => {
    if (!m[f]) throw new Error('registry module not found: public/app/' + f);
    return '/* ==== public/app/' + f + ' (leaf registry) ==== */\n'
           + stripModuleSyntax(m[f], f);
  }).join('\n\n');
}

/* core/storey-geometry.mjs (the heights and the plates the viewer and the roof read) as the
   one name they import it by, its own names kept private: `const SG = {...}`. */
function heightsScope(mods) {
  const f = 'core/storey-geometry.mjs', src = (mods || modules())[f];
  if (!src) throw new Error('module not found: public/app/' + f);
  const names = [...src.matchAll(/^export\s+(?:const|function)\s+(\w+)/gm)].map(m => m[1]);
  const rooms = require('./open_air.js');
  return 'const SG=(()=>{\n' + rooms.openAirSource() + rooms.wallEdgesSource() + stripModuleSyntax(src, f)
    + '\nreturn {' + names.join(',') + '};})();';
}

// What core/viewer.js imports from a leaf that a caller's list may leave out.
const VIEWER_LEAVES=[
  ['ZONE_LIB',['core/warehouse-zones.mjs']],
  ['apartmentDoorPairs',['core/apartment-door-pairs.mjs']],
  ['OBJ_AR,OBJ_LIB,PLAN_KINDS,STALL_PAINT,objKind,objMaterial,rampClimb,rampTop,stallLines',['generated/object-library.mjs','core/object-kinds.mjs']],
];
function nodeBundle(files) {
  const list = files || PURE;
  const mods = modules();
  /* السجلّان أوّلاً — بمفاتيحهما الحقيقية وختمهما — ثم الوحدات المطلوبة.
     كل ما عداهما يأتي من الملفّات نفسها: لا بدائل ولا أسماء مصطنعة. */
  const parts = [registryPrelude(mods)];
  if (list.includes('core/viewer.js')) parts.push(heightsScope(mods));
  for (const f of list) {
    if (REGISTRIES.indexOf(f) >= 0) continue;
    if (!mods[f]) throw new Error('module not found for node bundle: ' + f);
    if(f==='core/viewer.js')for(const [names,leaves] of VIEWER_LEAVES){
      // Browser ESM resolves these imports even when an older geometry test asks for viewer.js
      // explicitly. Import only the leaves it reads and keep their private names module-local;
      // the viewer does not depend on generation.
      if(leaves.every(leaf=>list.includes(leaf)))continue;
      parts.push('const {'+names+'}=(()=>{\n'+leaves.map(leaf=>stripModuleSyntax(mods[leaf],leaf)).join('\n')+'\nreturn {'+names+'};})();');
    }
    parts.push('/* ==== ' + f + ' ==== */\n' + stripModuleSyntax(mods[f], f));
  }
  return parts.join('\n\n');
}

module.exports = { localOrder, viewerOrder, readingOrder, LOCAL_FALLBACK, LOCAL_LATER, ROOT, PUB, APP, PURE, REGISTRIES, order, lazyOrder,
                   fullOrder, shell, modules,
                   appText, pageText, nodeBundle, heightsScope, registryPrelude,
                   stripModuleSyntax };
