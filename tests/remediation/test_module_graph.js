/* ============================================================================
   tests/remediation/test_module_graph.js — F-09: قفل خاصّية ترتيب التقييم.

   F-09 فكّك صفحةً واحدة (١٫٨٦ م.ب، نطاق واحد، ترتيب تقييم = ترتيب النصّ) إلى
   وحدات ES. ترتيب تقييم وحدات ES يتبع رسم الاستيراد لا ترتيب السطور، فحافةٌ
   واحدة إلى وحدة لاحقة تقلب الترتيب أو تفتح دورة، وعندها يقرأ مقطعٌ اسماً في
   منطقة الموت الزمني (TDZ) أو يقرأ `undefined` فيمرّ صامتاً. الخاصّية التي
   تحفظ التكافؤ مع الصفحة قبل التفكيك دقيقة وغير مرئية في أي اختبار آخر، ولذلك
   تُقفَل هنا صراحة، بمحلّل نحويّ حقيقي لا بتعبير نمطي:

     §1  كل وحدة تحت public/app (عدا boot/ و styles/) إمّا يستوردها main.js
         مرّة واحدة بالضبط، وإمّا هي مُعلَنة مؤجَّلة في tools/frontend_lazy.txt
         ولا يستوردها أحدٌ استيراداً ساكناً البتّة — بل تُجلَب بنداء import()
         واحد من ui/panels-entry.js وحده. وmain.js لا يحمل منطقاً: استيراد فقط.
     §2  رسم الاستيراد الطرفيّ الأوّل لا دوري.
     §3  كل حافّة تشير إلى الوراء في ترتيب استيراد main.js.
     §4  لا معرّف حرّ غير محلول في أي وحدة خارج قائمة tools/frontend_globals.txt.
     §5  __ACS_LATE لا يُقرأ إلّا من وحدة أسبق من مالكه، ولا يُكتَب إلّا بسطر
         النشر الواحد Object.assign(__ACS_LATE, {…}) في آخر الوحدة المالكة.

   المحلّل: حزمة Babel المضمّنة في playwright (لا شبكة، لا تثبيت) — نفس المحلّل
   الذي يستعمله tools/frontend_analyze.js و tests/phase3/lib/extract_browser_bundle.js.
   ============================================================================ */
'use strict';
const fs = require('fs');
const path = require('path');

const HERE = __dirname;
const ROOT = path.resolve(HERE, '..', '..');
const APP = require(path.join(ROOT, 'tests', 'lib', 'app_source.js'));
const B = require(path.join(ROOT, 'node_modules', 'playwright', 'lib',
                            'transform', 'babelBundle.js'));

let pass = 0, fail = 0;
const chk = (n, c, d) => { c ? (pass++, console.log('  ✓', n))
                             : (fail++, console.log('  ✗', n,
                                                    d === undefined ? '' : d)); };

const mods = APP.modules();
const order = APP.order();          /* المشحون: ترتيب main.js */
const local = APP.localOrder();
const LOCAL = new Set(local);
const lazy = APP.lazyOrder();       /* المؤجَّل: tools/frontend_lazy.txt */
const fullOrder = APP.fullOrder();  /* ترتيب التقييم الكامل */
const LAZY = new Set(lazy);
const LAZY_ENTRY = 'ui/panels-entry.js';
const ENTRY = 'main.js';
/* boot/ سكربتات كلاسيكية يحمّلها <script> في القشرة قبل خريطة الاستيراد،
   وstyles/ ورقة أنماط — لا واحد منهما وحدة ES يستوردها main.js. */
const isBoot = f => f.indexOf('boot/') === 0;
const graphModules = Object.keys(mods)
  .filter(f => !isBoot(f) && f !== ENTRY).sort();

/* المعرّفات المسموح بقاؤها حرّة — تُقرأ من الملفّ المعلن، لا من قائمة هنا. */
const DECLARED_GLOBALS = new Set(
  fs.readFileSync(path.join(ROOT, 'tools', 'frontend_globals.txt'), 'utf8')
    .split('\n').map(s => s.trim()).filter(s => s && s[0] !== '#'));
/* استثناءان مسمّيان لا يزيدان صلاحية أحد:
     addEventListener — window.addEventListener بلا مؤهِّل؛ اسم بيئة متصفّح
       قائم مثل كل ما في القائمة، وغيابه عنها ثغرةٌ في tools/frontend_globals.txt
       مُبلَّغ عنها (لا يجوز لهذه المجموعة تعديل tools/).
     arguments — كلمة اللغة داخل دالّة عادية؛ Babel لا يُنشئ لها ارتباطاً في
       النطاق فتظهر «حرّة» وهي ليست كذلك. */
const PARSER_AND_ENV_EXEMPT = new Set(['addEventListener', 'arguments']);

function parse(src, label, isModule) {
  return B.babelParse(src, String(label).replace(/[^A-Za-z0-9_.-]/g, '_'),
                      isModule);
}

/* ── §1 — كل وحدة مستوردة من main.js مرّة واحدة بالضبط ───────────────────── */
console.log('\n== §1 — MAIN.JS IS THE ONE ENTRY, AND IT IMPORTS EVERY MODULE '
            + 'EXACTLY ONCE ==');
chk('the entry module exists', !!mods[ENTRY]);
chk('the module set is not empty — this suite would otherwise be vacuous',
    graphModules.length >= 19, String(graphModules.length));
{
  const ast = parse(mods[ENTRY], ENTRY, true);
  const body = ast.program.body;
  chk('main.js carries no logic: every top-level statement is an import',
      body.length > 0 && body.every(s => s.type === 'ImportDeclaration'),
      JSON.stringify(Array.from(new Set(body.map(s => s.type)))));
  chk('every main.js import is a bare side-effect import of a relative module',
      body.every(s => s.specifiers.length === 0
                      && /^\.\//.test(s.source.value)),
      JSON.stringify(body.filter(s => s.specifiers.length)
        .map(s => s.source.value)));
  chk('the reader agrees with the parser on the import order',
      JSON.stringify(order)
      === JSON.stringify(body.map(s => s.source.value.replace(/^\.\//, ''))),
      JSON.stringify(order));
}
{
  const seen = {};
  order.forEach(f => { seen[f] = (seen[f] || 0) + 1; });
  chk('no module is imported twice by main.js',
      Object.keys(seen).every(k => seen[k] === 1),
      JSON.stringify(Object.keys(seen).filter(k => seen[k] > 1)));
  chk('every module main.js imports really exists on disk',
      order.every(f => !!mods[f]),
      JSON.stringify(order.filter(f => !mods[f])));
  const missing = graphModules.filter(f => fullOrder.indexOf(f) < 0);
  chk('not one module under public/app is orphaned — every non-boot, '
      + 'non-style module is either imported by main.js or declared lazy',
      missing.length === 0, JSON.stringify(missing));
  chk('main.js imports nothing beyond those modules',
      order.every(f => graphModules.indexOf(f) >= 0),
      JSON.stringify(order.filter(f => graphModules.indexOf(f) < 0)));
  chk('the declared lazy set and the eager order are disjoint — no module is '
      + 'both shipped and deferred',
      lazy.every(f => order.indexOf(f) < 0),
      JSON.stringify(lazy.filter(f => order.indexOf(f) >= 0)));
  chk('every declared lazy module really exists on disk',
      lazy.every(f => !!mods[f]),
      JSON.stringify(lazy.filter(f => !mods[f])));
  chk('the lazy declaration is not vacuous — it defers real modules',
      lazy.length >= 1, String(lazy.length));
  chk('the two leaf registries are imported first, in the declared order',
      JSON.stringify(order.slice(0, APP.REGISTRIES.length))
      === JSON.stringify(APP.REGISTRIES),
      JSON.stringify(order.slice(0, 2)));
}

/* ── الرسم: الحوافّ الطرفية الأولى وحدها (three وتوابعها خارجيّة) ────────── */
const EXTERNAL_PREFIX = 'three';
const edges = [];          /* [from, to] لكل استيراد طرفيّ أوّل */
const external = new Set();
const astOf = {};
for (const f of Object.keys(mods)) {
  const isMod = !isBoot(f);
  let ast;
  try { ast = parse(mods[f], f, isMod); }
  catch (e) { chk('public/app/' + f + ' parses', false, String(e.message)); continue; }
  astOf[f] = ast;
  if (isBoot(f)) continue;
  for (const st of ast.program.body) {
    if (st.type !== 'ImportDeclaration' && st.type !== 'ExportNamedDeclaration'
        && st.type !== 'ExportAllDeclaration') continue;
    const spec = st.source && st.source.value;
    if (!spec) continue;
    if (spec[0] === '.') {
      edges.push([f, path.posix.normalize(
        path.posix.join(path.posix.dirname(f), spec))]);
    } else external.add(spec);
  }
}
const firstParty = edges.filter(e => e[0] !== ENTRY);
// Launch round 3 (L3-8, deliberate): the visitor's staging (furniture, presentation only)
// is declared by both the local route and the 3D viewer route, so the designer's model is
// furnished as the visitor's tour is. A viewer-route module may import those two modules;
// an account module still may not (below: nothing eager reaches the viewer route).
// Launch round 4 (deliberate): the visitor's tap rule and the walks' shared pace and Esc
// join them, so the signed-in viewers open a room's card on a tap and walk as the tour does.
// Real furniture (render/furniture-models.mjs, Poly Haven pieces for some drawn shapes) is part
// of the staging: staging.mjs imports it, so both routes carry it, before the staging.
// 2026-12-08 (deliberate): the street beside the plot (render/street-band.mjs, presentation only)
// joins them, so the visitor's tour and the approved viewer draw the same street.
// 2026-12-23 (deliberate): the staging's woven and wooden surfaces and its fixed finishing
// (render/surface-patterns.mjs, render/interior-fitout.mjs) load before it on both routes, and
// the soft light of a resting view (render/realism.mjs) is the approved viewer's own.
// 2026-12-25 (deliberate): the list of a plan's pieces and how a word reads as one of them, which
// the staging reads (generated/object-library.mjs, core/object-kinds.mjs; plain data).
const SHARED_STAGING=['generated/object-library.mjs','core/object-kinds.mjs','render/surface-patterns.mjs','render/interior-fitout.mjs','render/staging-plan.mjs','render/furniture-models.mjs','render/staging.mjs','render/street-band.mjs','ui/tap-gesture.mjs','ui/walk-rules.mjs','ui/finish-palette.mjs','render/realism.mjs'];
const viewerDeclared=new Set(APP.viewerOrder());
chk('the local and 3D viewer routes share the staging, the street band, the tap and walk rules, the finish palette and the soft light, and nothing else',
    JSON.stringify(local.filter(f=>viewerDeclared.has(f)))===JSON.stringify(SHARED_STAGING),
    JSON.stringify(local.filter(f=>viewerDeclared.has(f))));
const localLeaks=edges.filter(([a,b])=>LOCAL.has(b)&&!LOCAL.has(a)&&!LAZY.has(a)&&!(viewerDeclared.has(a)&&viewerDeclared.has(b)));
chk('account entry cannot statically load any local GPU route module',localLeaks.length===0,JSON.stringify(localLeaks));
const routeSource=mods['ui/local-studio-entry.mjs'];
const routeImports=[...routeSource.matchAll(/import\('\.\.\/(.+?)'\)/g)].map(match=>match[1]);
chk('local route declaration matches actual import calls in order',JSON.stringify(routeImports)===JSON.stringify(local));
// Review 2026-11-30 (#22): the 3D viewer route (tools/frontend_viewer.txt) is
// loaded by the account workspace with import() when 3D is opened; no account
// module reaches it, or three, statically, so a failed load of three cannot
// stop sign-in, 2D review, approval or file export.
const viewer=APP.viewerOrder(),VIEWER=new Set(viewer),EAGER=new Set(order);
const viewerImports=[...mods['ui/connected-workspace.mjs'].matchAll(/import\('(\.\.?\/.+?)'\)/g)]
  .map(match=>path.posix.normalize(path.posix.join('ui',match[1])));
// Six since launch round 3 (L3-8): the staging joined the route, before the viewer that uses it;
// eight since round 4: the tap rule and the walk rules, before the viewer too; nine since round 5:
// the sheets' north marker for the views from above (render/north-marker.mjs), before the viewer;
// eleven since 2026-12-08: the real furniture the staging imports (render/furniture-models.mjs),
// before the staging, and the street beside the plot (render/street-band.mjs), before the viewer;
// twelve since 2026-12-10: the model's tools under the model (ui/model-tools.mjs), before the viewer.
// thirteen since 2026-12-17: the approved file's reading (core/approved-gltf.mjs), shared with the
// visitor studio, before the viewer that imports it; and since 2026-12-28 a stair's drawn parts
// (core/stair-parts.mjs), shared and declared in the same way.
chk('3D viewer route declaration matches the workspace import() calls in order',
    viewer.length===19&&viewer.indexOf('generated/object-library.mjs')>=0&&viewer.indexOf('generated/object-library.mjs')<viewer.indexOf('core/object-kinds.mjs')&&viewer.indexOf('core/object-kinds.mjs')<viewer.indexOf('render/staging-plan.mjs')&&viewer.indexOf('ui/finish-palette.mjs')<viewer.indexOf('ui/model-tools.mjs')&&viewer.indexOf('core/approved-gltf.mjs')>=0&&viewer.indexOf('core/approved-gltf.mjs')<viewer.indexOf('ui/approved-viewer.mjs')&&viewer.indexOf('ui/model-tools.mjs')>=0&&viewer.indexOf('ui/model-tools.mjs')<viewer.indexOf('ui/approved-viewer.mjs')&&viewer.indexOf('render/furniture-models.mjs')>=0&&viewer.indexOf('render/furniture-models.mjs')<viewer.indexOf('render/staging.mjs')&&viewer.indexOf('render/north-marker.mjs')>=0&&viewer.indexOf('render/north-marker.mjs')<viewer.indexOf('ui/approved-viewer.mjs')&&['render/staging.mjs','render/street-band.mjs','ui/tap-gesture.mjs','ui/walk-rules.mjs','ui/finish-palette.mjs'].every(f=>viewer.indexOf(f)>=0&&viewer.indexOf(f)<viewer.indexOf('ui/approved-viewer.mjs'))&&JSON.stringify(viewerImports)===JSON.stringify(viewer),JSON.stringify(viewerImports));
const viewerLeaks=edges.filter(([a,b])=>VIEWER.has(b)&&(EAGER.has(a)||a===ENTRY));
chk('no account module, main.js included, statically imports the 3D viewer route',viewerLeaks.length===0,JSON.stringify(viewerLeaks));
// «فهمنا من وصفك» before a full design (tools/frontend_reading.txt): the design's start fetches it with
// one import(), only where the server reads descriptions; with the switch closed no page loads it.
const reading=APP.readingOrder(),readingImports=[...mods['ui/design-start.mjs'].matchAll(/import\('(\.\.?\/.+?)'\)/g)]
  .map(match=>path.posix.normalize(path.posix.join('ui',match[1])));
chk('the list of what was understood is fetched by the design\'s start alone, never statically',
    reading.length===1&&JSON.stringify(reading)===JSON.stringify(readingImports)&&reading.every(f=>!EAGER.has(f))&&!edges.some(([,to])=>reading.includes(to)),
    JSON.stringify([reading,readingImports,edges.filter(([,to])=>reading.includes(to))]));
const threeImporters=Object.keys(astOf).filter(f=>astOf[f].program.body.some(st=>
  (st.type==='ImportDeclaration'||st.type==='ExportNamedDeclaration'||st.type==='ExportAllDeclaration')
  &&st.source&&/^three(\/|$)/.test(st.source.value)));
chk('three is imported statically only inside the viewer and local routes, never by an account module',
    threeImporters.length>0&&threeImporters.every(f=>!EAGER.has(f)&&f!==ENTRY),JSON.stringify(threeImporters.filter(f=>EAGER.has(f))));
const recoveryImports=[],webglImports=[],laterImports=[];
B.traverse(astOf['ui/local-studio-entry.mjs'],{
  CallExpression(p){
    if(p.node.callee.type!=='Import')return;
    const target=p.node.arguments[0];
    if(target?.type!=='StringLiteral')return;
    const recovery=p.findParent(parent=>{
      const call=parent.parentPath?.node;
      return parent.isArrowFunctionExpression()&&parent.node.async&&
        call?.type==='CallExpression'&&call.callee.type==='MemberExpression'&&
        !call.callee.computed&&call.callee.property.name==='catch';
    });
    const later=p.findParent(parent=>parent.isObjectProperty()&&parent.node.key.name==='light');
    (recovery?recoveryImports:later?laterImports:webglImports).push(target.value.replace(/^\.\.\//,''));
  }
});
chk('the three declared recovery modules are exactly the real route catch-branch imports',
    APP.LOCAL_FALLBACK.length===3&&JSON.stringify(recoveryImports)===JSON.stringify(APP.LOCAL_FALLBACK),
    JSON.stringify(recoveryImports));
chk('the soft light is fetched after the studio opens, by its own loader',
    JSON.stringify(laterImports)===JSON.stringify(APP.LOCAL_LATER),JSON.stringify(laterImports));
chk('every remaining local module belongs to the successful WebGL path',
    JSON.stringify(webglImports)===JSON.stringify(local.filter(f=>!APP.LOCAL_FALLBACK.includes(f)&&!APP.LOCAL_LATER.includes(f))),
    JSON.stringify(webglImports));
// Review 2026-11-30 (#30): the guest boot order is written three times — the
// manifest (tools/frontend_local.txt), the literal import() chain and LOCAL_ROUTE,
// the modulepreload list. The chain stays literal: the index guard, the bundle
// report and the deploy closure read static import() calls. The two checks above
// hold the chain to the manifest; this one holds the preload list to the chain.
// Before it, a module dropped from LOCAL_ROUTE passed every gate.
let preloadRoute=null;
B.traverse(astOf['ui/local-studio-entry.mjs'],{
  VariableDeclarator(p){
    if(p.node.id.name!=='LOCAL_ROUTE'||p.node.init?.type!=='ArrayExpression')return;
    preloadRoute=p.node.init.elements.map(e=>e?.type==='StringLiteral'?e.value.replace(/^\.\.\//,''):null);
  }
});
chk('the modulepreload list (LOCAL_ROUTE) is the successful WebGL path, module for module and in order',
    Array.isArray(preloadRoute)&&preloadRoute.length>20&&JSON.stringify(preloadRoute)===JSON.stringify(webglImports),
    JSON.stringify(preloadRoute));
const fallbackLeaks=edges.filter(([from,to])=>APP.LOCAL_FALLBACK.includes(to)&&!APP.LOCAL_FALLBACK.includes(from));
chk('no WebGL or account module statically imports a recovery-only module',
    fallbackLeaks.length===0,JSON.stringify(fallbackLeaks));
// Exercise the actual browser readiness predicate without launching a GPU.
// Missing any one successful-path import must still block readiness, while
// the separately tested software branch is legitimately absent in this path.
const bootSource=fs.readFileSync(path.join(ROOT,'tests/deploy/verify_page_boot.js'),'utf8');
const readyDeclaration=parse(bootSource,'verify_page_boot.js',false).program.body
  .find(node=>node.type==='FunctionDeclaration'&&node.id.name==='localStudioReady');
const requiredWebglPaths=webglImports.map(file=>'/app/'+file);
let resources=requiredWebglPaths.map(file=>({name:'http://localhost'+file,responseEnd:1}));
const readyPredicate=require('node:vm').runInNewContext(
  bootSource.slice(readyDeclaration.start,readyDeclaration.end)+';localStudioReady;',
  {URL,window:{ACS:{ready:true,openWorkspace(){}}},performance:{getEntriesByType(){return resources;}}});
chk('successful WebGL readiness does not require recovery-only resources',
    readyPredicate(requiredWebglPaths));
const missingImportWitness=requiredWebglPaths.every(missing=>{
  resources=requiredWebglPaths.filter(file=>file!==missing)
    .map(file=>({name:'http://localhost'+file,responseEnd:1}));
  return !readyPredicate(requiredWebglPaths);
});
chk('NEGATIVE WITNESS — omitting ANY successful-path module blocks boot readiness',
    requiredWebglPaths.length>20&&missingImportWitness);


console.log('\n== §2 — THE FIRST-PARTY IMPORT GRAPH IS ACYCLIC ==');
chk('every module parsed', Object.keys(astOf).length === Object.keys(mods).length,
    Object.keys(astOf).length + '/' + Object.keys(mods).length);
chk('the graph is not empty — this suite would otherwise be vacuous',
    firstParty.length >= 50, String(firstParty.length));
chk('every import target resolves to a real module under public/app',
    edges.every(e => !!mods[e[1]]),
    JSON.stringify(edges.filter(e => !mods[e[1]])));
// A name taken from a module that no longer gives it stops the whole route in the browser, with
// nothing said on the page (25 December: the 3D studio stayed shut on a moved name).
{
  const given={};
  const bound=n=>!n?[]:n.type==='Identifier'?[n.name]:n.type==='ObjectPattern'?n.properties.flatMap(p=>bound(p.value||p.argument))
    :n.type==='ArrayPattern'?n.elements.flatMap(bound):n.type==='AssignmentPattern'?bound(n.left):[];
  for(const [f,ast] of Object.entries(astOf)){
    const names=given[f]=new Set();
    for(const st of ast.program.body){
      if(st.type==='ExportDefaultDeclaration')names.add('default');
      if(st.type==='ExportAllDeclaration')names.add('*');
      if(st.type!=='ExportNamedDeclaration')continue;
      st.specifiers.forEach(x=>names.add(x.exported.name||x.exported.value));
      const d=st.declaration;if(d)(d.declarations?d.declarations.flatMap(x=>bound(x.id)):[d.id.name]).forEach(x=>names.add(x));
    }
  }
  const missing=[];let taken=0;
  for(const [f,ast] of Object.entries(astOf))for(const st of ast.program.body){
    if(!st.source||st.source.value[0]!=='.'||!/^(Import|ExportNamed)Declaration$/.test(st.type))continue;
    const from=path.posix.normalize(path.posix.join(path.posix.dirname(f),st.source.value));
    for(const x of st.specifiers){
      const name=x.type==='ImportDefaultSpecifier'?'default':x.type==='ImportSpecifier'?(x.imported.name||x.imported.value):x.type==='ExportSpecifier'?x.local.name:null;
      if(!name)continue;taken++;
      if(!given[from]?.has(name)&&!given[from]?.has('*'))missing.push(f+' takes '+name+' from '+from);
    }
  }
  chk('every name a module takes is given by the module it takes it from',taken>300&&!missing.length,JSON.stringify(missing));
}
chk('the only bare specifiers are the three renderer entries declared in the '
    + 'import map',
    Array.from(external).every(s => s === EXTERNAL_PREFIX
      || s.indexOf(EXTERNAL_PREFIX + '/') === 0),
    JSON.stringify(Array.from(external).sort()));
{
  /* بحث عمق أوّل بثلاثة ألوان — يُبلّغ الدورة كاملة لا مجرّد وجودها */
  const adj = {};
  edges.forEach(([a, b]) => { (adj[a] = adj[a] || []).push(b); });
  const colour = {}, stack = [];
  let cycle = null;
  const walk = n => {
    if (cycle) return;
    colour[n] = 1; stack.push(n);
    for (const m of (adj[n] || [])) {
      if (colour[m] === 1) { cycle = stack.slice(stack.indexOf(m)).concat([m]); return; }
      if (!colour[m]) { walk(m); if (cycle) return; }
    }
    colour[n] = 2; stack.pop();
  };
  Object.keys(mods).filter(f => !isBoot(f)).forEach(f => { if (!colour[f]) walk(f); });
  chk('there is no import cycle anywhere in public/app', cycle === null,
      cycle ? cycle.join(' -> ') : '');
  chk('the traversal really reached every module (it did not stop early)',
      Object.keys(mods).filter(f => !isBoot(f)).every(f => colour[f] === 2),
      JSON.stringify(Object.keys(mods).filter(f => !isBoot(f) && colour[f] !== 2)));
}

console.log('\n== §3 — EVERY EDGE POINTS BACKWARDS IN MAIN.JS IMPORT ORDER ==');
{
  const forward = firstParty.filter(([a, b]) => {
    const ia = fullOrder.indexOf(a), ib = fullOrder.indexOf(b);
    return ia < 0 || ib < 0 || ib >= ia;
  });
  chk('no module imports one that is evaluated later or at the same rank in '
      + 'the combined (eager then lazy) evaluation order',
      forward.length === 0,
      JSON.stringify(forward.map(e => e[0] + ' -> ' + e[1]).slice(0, 8)));
  /* الخاصّية التي تجعل التأجيل تأجيلاً فعلاً: لا وحدة مشحونة تستورد وحدة
     مؤجَّلة استيراداً ساكناً. حافّة واحدة كهذه تُعيد الوحدة إلى إغلاق الإقلاع
     صامتةً، فتبقى الأرقام في bundle_report.json تدّعي تأجيلاً لا وجود له. */
  const leaked = edges.filter(([a, b]) => LAZY.has(b) && !LAZY.has(a));
  chk('not one eager module — main.js included — statically imports a declared '
      + 'lazy module; otherwise the deferral is undone without a trace',
      leaked.length === 0,
      JSON.stringify(leaked.map(e => e[0] + ' -> ' + e[1])));
  chk('main.js itself imports nothing but graph modules (its own edges are the '
      + 'entry edges, not intra-graph edges)',
      edges.filter(e => e[0] === ENTRY).every(e => order.indexOf(e[1]) >= 0));
  /* الترتيب المستقرّ: ترتيب main.js هو ترتيب طوبولوجي صالح للرسم. لو كان
     صالحاً لكن غير الترتيب المشحون لتغيّر زمن التقييم بلا أن يظهر أعلاه. */
  const rank = {}; fullOrder.forEach((f, i) => { rank[f] = i; });
  chk('the combined evaluation order is a valid topological order of the whole '
      + 'graph',
      firstParty.every(([a, b]) => rank[b] < rank[a]));
}

console.log('\n== §4 — NO UNRESOLVED FREE IDENTIFIER IN ANY MODULE ==');
{
  let checked = 0;
  const offenders = [];
  for (const f of Object.keys(astOf)) {
    let globals = [];
    B.traverse(astOf[f], { Program(p) {
      globals = Object.keys(p.scope.globals || {}); p.stop(); } });
    checked++;
    const bad = globals.filter(n => !DECLARED_GLOBALS.has(n)
                                    && !PARSER_AND_ENV_EXEMPT.has(n));
    if (bad.length) offenders.push(f + ': ' + bad.join(', '));
  }
  chk('every file under public/app was scanned', checked === Object.keys(mods).length,
      checked + '/' + Object.keys(mods).length);
  chk('not one module reaches for a name that is neither imported, nor '
      + 'declared, nor a declared browser global',
      offenders.length === 0, JSON.stringify(offenders.slice(0, 8)));
  chk('the declared-globals list is the real one and is not empty',
      DECLARED_GLOBALS.size >= 100 && DECLARED_GLOBALS.has('window')
      && DECLARED_GLOBALS.has('document'), String(DECLARED_GLOBALS.size));
  chk('the two named exemptions stay exactly two — no quiet growth',
      PARSER_AND_ENV_EXEMPT.size === 2);
}

console.log('\n== §5 — __ACS_LATE IS READ EARLY AND WRITTEN ONCE, BY ITS OWNER ==');
{
  const REG = 'late-bindings.js';
  /* مفاتيح السجلّ كما هي في الملفّ — من الشجرة لا بتعبير نمطي */
  const regKeys = [];
  /* مفتاحٌ واصل (get/set) هو زوجُ عُقَد في الشجرة لمفتاحٍ واحد؛ يُسجَّل باسمه
     مرّةً، ويُذكَر هنا لأن `model` و`lastBuilding` صارا واصلَين. */
  const accessorKeys = new Set();
  let sealed = false;
  B.traverse(parse(mods[REG], REG, true), {
    CallExpression(p) {
      const c = p.node.callee;
      if (c.type === 'MemberExpression' && c.object.name === 'Object'
          && c.property.name === 'seal' && p.node.arguments[0]
          && p.node.arguments[0].type === 'ObjectExpression') {
        sealed = true;
        p.node.arguments[0].properties.forEach(pr => {
          if (pr.type === 'ObjectMethod' && (pr.kind === 'get' || pr.kind === 'set'))
            accessorKeys.add(pr.key.name);
          if (regKeys.indexOf(pr.key.name) < 0) regKeys.push(pr.key.name);
        });
      }
    }
  });
  chk('the registry is a sealed object literal, so an unregistered name cannot '
      + 'be published by accident', sealed && regKeys.length > 0);
  /* كانت عشرين. صارت اثنتين وعشرين لأن اسمين منها لا يُكتبان مرّة واحدة:
     `model` و`lastBuilding` يعاد إسنادهما عند كل تحميل، وObject.assign ينسخ
     القيمة لا الربط، فبقي القرّاء يرون null إلى الأبد (verifyVisibleModel
     model_loaded:false مع شبكاتٍ محسوبة، canonicalTransformSnapshot
     available:false — مقيس في CI ومحلياً). لكلٍّ منهما الآن مرجعٌ حيّ
     modelRef/lastBuildingRef ينشره المالك، والمفتاح القديم واصلٌ يقرأ عبره. */
  chk('the registry declares the twenty-two forward references it is documented '
      + 'to (twenty values + two live references)',
      regKeys.length === 22, String(regKeys.length));
  chk('the two names that are reassigned after publish are ACCESSORS, not '
      + 'value slots — a value slot is exactly the snapshot bug',
      accessorKeys.has('model') && accessorKeys.has('lastBuilding')
      && accessorKeys.size === 2, JSON.stringify([...accessorKeys]));
  chk('and each accessor has a live-reference slot beside it',
      regKeys.indexOf('modelRef') >= 0 && regKeys.indexOf('lastBuildingRef') >= 0);
  /* القياس الحيّ للآلية على السجلّ الحقيقيّ الموجود في هذا النطاق (يُحمَّل من
     ملفّه عبر tests/lib/run.js): نشرٌ بالقيمة لقطةٌ، ونشرٌ بالمرجع حيّ. */
  if (typeof __ACS_LATE !== 'undefined') {
    const savedRef = __ACS_LATE.modelRef, savedVal = __ACS_LATE.model;
    let live = { n: 1 };
    Object.assign(__ACS_LATE, { model: live, modelRef: undefined });
    live = { n: 2 };
    chk('NEGATIVE WITNESS — a value published through Object.assign is a snapshot: '
        + 'reassigning the owner\'s binding does not reach the registry',
        __ACS_LATE.model && __ACS_LATE.model.n === 1);
    Object.assign(__ACS_LATE, { modelRef: () => live });
    live = { n: 3 };
    chk('a live reference published beside it makes __ACS_LATE.model follow the '
        + 'owner\'s CURRENT binding — readers are unchanged',
        __ACS_LATE.model && __ACS_LATE.model.n === 3);
    Object.assign(__ACS_LATE, { modelRef: savedRef, model: savedVal });
  } else {
    console.log('  · live registry witness NOT VERIFIED here (no bundle scope)');
  }

  const reads = {};          /* module -> Set(name) */
  const publishedBy = {};    /* name -> [module] */
  const pubStatements = {};  /* module -> count of publish statements */
  const violations = [];
  for (const f of graphModules) {
    const seen = new Set();
    B.traverse(astOf[f], {
      MemberExpression(p) {
        const n = p.node;
        if (n.object.type !== 'Identifier' || n.object.name !== '__ACS_LATE') return;
        if (n.computed) {
          violations.push(f + ': computed access to __ACS_LATE defeats the '
                          + 'static check'); return; }
        seen.add(n.property.name);
      },
      AssignmentExpression(p) {
        const l = p.node.left;
        if (l.type === 'MemberExpression' && l.object.type === 'Identifier'
            && l.object.name === '__ACS_LATE')
          violations.push(f + ': assigns __ACS_LATE.' + (l.property.name || '?')
                          + ' directly instead of the single publish line');
      },
      UpdateExpression(p) {
        const a = p.node.argument;
        if (a.type === 'MemberExpression' && a.object.type === 'Identifier'
            && a.object.name === '__ACS_LATE')
          violations.push(f + ': mutates __ACS_LATE in place');
      }
    });
    /* سطر النشر: تعليمة عليا وحيدة بالشكل القانوني الوحيد */
    let count = 0;
    for (const st of astOf[f].program.body) {
      if (st.type !== 'ExpressionStatement') continue;
      const e = st.expression;
      if (!e || e.type !== 'CallExpression') continue;
      const c = e.callee;
      if (c.type !== 'MemberExpression' || c.object.name !== 'Object'
          || c.property.name !== 'assign') continue;
      if (!e.arguments[0] || e.arguments[0].name !== '__ACS_LATE') continue;
      count++;
      if (e.arguments.length !== 2 || e.arguments[1].type !== 'ObjectExpression') {
        violations.push(f + ': the publish line is not a plain object literal');
        continue; }
      for (const pr of e.arguments[1].properties) {
        if (pr.type !== 'ObjectProperty' || !pr.shorthand
            || pr.key.type !== 'Identifier') {
          violations.push(f + ': the publish line uses a non-shorthand key');
          continue; }
        (publishedBy[pr.key.name] = publishedBy[pr.key.name] || []).push(f);
        seen.delete(pr.key.name);
      }
    }
    if (count > 1) violations.push(f + ': ' + count + ' publish lines, expected one');
    if (seen.size) reads[f] = seen;
  }

  chk('no module writes into __ACS_LATE by any route other than its one '
      + 'Object.assign publish line', violations.length === 0,
      JSON.stringify(violations.slice(0, 6)));
  const owned = Object.keys(publishedBy).sort();
  chk('every registry key is published by exactly one module',
      owned.every(n => publishedBy[n].length === 1),
      JSON.stringify(owned.filter(n => publishedBy[n].length > 1)));
  chk('the published names are exactly the registry keys — no key is dead and '
      + 'no name is published without a slot',
      JSON.stringify(owned) === JSON.stringify(regKeys.slice().sort()),
      JSON.stringify({ published: owned, registry: regKeys.slice().sort() }));

  const readers = Object.keys(reads).sort();
  chk('the registry is actually used — this section would otherwise be vacuous',
      readers.length >= 3
      && readers.reduce((s, f) => s + reads[f].size, 0) >= 20,
      JSON.stringify(readers.map(f => f + '=' + reads[f].size)));
  const late = [];
  const orphan = [];
  const eagerSet = new Set(order.concat(local));
  readers.forEach(f => reads[f].forEach(n => {
    if (!publishedBy[n]) { orphan.push(f + ' reads ' + n + ' — nobody publishes it');
      return; }
    const owner = publishedBy[n][0];
    if (fullOrder.indexOf(f) < fullOrder.indexOf(owner)) return;   /* إحالة أمامية */
    /* KI-12 — الحالة الثانية المشروعة. القاعدة أعلاه تقول: لا تستعمل السجلّ
       حيث يصلح استيراد ساكن؛ فإن كان المالك أسبق فاستورده مباشرةً. وحدةٌ
       مؤجَّلة تكسر هذه القاعدة شكلاً لا معنى: كانت مشحونة قبل مالكها فكُتبت
       بالسجلّ بحقّ، وتأجيلها نقلها إلى ما بعده. الاسم عندئذ منشورٌ حتماً قبل
       أن تُجلَب الوحدة أصلاً — أي أضمن مما كان، لا أقلّ. وتحرير استيرادات
       وحدة مولَّدة يدوياً ممنوع بترويستها، فالسجلّ يبقى.
       الشرط الذي يُبقي هذا صحيحاً ولا يفتح باباً: المالك نفسه **مشحون**.
       مؤجَّلٌ يقرأ اسماً يملكه مؤجَّلٌ آخر لا ضمان له، ويُبلَّغ كما كان. */
    if (LAZY.has(f) && eagerSet.has(owner)) return;
    late.push(f + ' reads ' + n + ' owned by ' + owner
      + (LAZY.has(f) ? ' — a lazy module may only read names owned by eager ones'
                     : ' — the owner is not evaluated later, so a static import '
                       + 'belongs here instead of the registry'));
  }));
  chk('every __ACS_LATE name a module reads is really published somewhere',
      orphan.length === 0, JSON.stringify(orphan.slice(0, 6)));
  chk('a module only ever reads a __ACS_LATE name whose owner the combined '
      + 'order evaluates strictly earlier — which is exactly why the edge was moved '
      + 'into the registry instead of becoming a forward import',
      late.length === 0, JSON.stringify(late.slice(0, 6)));
  /* الشرط الآخر الذي يجعل السجلّ آمناً: القراءة داخل دالّة، لا وقت التقييم */
  const evalTime = [];
  readers.forEach(f => {
    B.traverse(astOf[f], {
      MemberExpression(p) {
        const n = p.node;
        if (n.object.type !== 'Identifier' || n.object.name !== '__ACS_LATE') return;
        if (p.getFunctionParent()) return;
        if (p.findParent(x => x.isExpressionStatement()
              && x.node.expression.type === 'CallExpression')) { /* سطر النشر */ }
        evalTime.push(f + ': __ACS_LATE.' + n.property.name
                      + ' is read at evaluation time, not inside a function');
      }
    });
  });
  chk('no __ACS_LATE name is read while a module is being evaluated — every '
      + 'read sits inside a function, so the registry is full by call time',
      evalTime.length === 0, JSON.stringify(evalTime.slice(0, 6)));
}

/* ── §6 — كل وحدة مؤجَّلة تُجلَب بنداء import() واحد من المدخل وحده ───────── */
console.log('\n== §6 — EVERY DECLARED LAZY MODULE IS FETCHED BY EXACTLY ONE '
            + 'DYNAMIC IMPORT, FROM THE PANEL ENTRY ALONE ==');
{
  /* نُحصي نداءات import('…') بالمحلّل لا بتعبير نمطي: نصّ يشبه النداء داخل
     تعليق أو سلسلة كان سيُحتسَب، فيبدو العقد محفوظاً وهو ليس كذلك. */
  const dynamic = [];                       /* [module, resolvedTarget] */
  for (const f of Object.keys(astOf)) {
    if (isBoot(f)) continue;
    B.traverse(astOf[f], {
      Import(p2) {
        const call = p2.parentPath && p2.parentPath.node;
        if (!call || call.type !== 'CallExpression') return;
        const arg = call.arguments[0];
        if (!arg || arg.type !== 'StringLiteral') {
          dynamic.push([f, null]);          /* محدِّد غير ساكن — يُبلَّغ */
          return;
        }
        const spec = arg.value;
        dynamic.push([f, spec[0] === '.'
          ? path.posix.normalize(path.posix.join(path.posix.dirname(f), spec))
          : spec]);
      },
    });
  }
  const toLazy = dynamic.filter(([, t]) => t && LAZY.has(t));
  chk('every dynamic import specifier is a static string — nothing is computed '
      + 'at runtime, so this graph is knowable at build time',
      dynamic.every(([, t]) => t !== null),
      JSON.stringify(dynamic.filter(([, t]) => t === null).map(e => e[0])));
  chk('every declared lazy module is the target of at least one dynamic import',
      lazy.every(f => toLazy.some(([, t]) => t === f)),
      JSON.stringify(lazy.filter(f => !toLazy.some(([, t]) => t === f))));
  {
    const counts = {};
    toLazy.forEach(([, t]) => { counts[t] = (counts[t] || 0) + 1; });
    chk('no lazy module is fetched from two places — one call site, one owner',
        Object.keys(counts).every(k => counts[k] === 1),
        JSON.stringify(Object.keys(counts).filter(k => counts[k] > 1)));
  }
  chk('the panel entry is the only module that fetches a lazy layer',
      toLazy.every(([f]) => f === LAZY_ENTRY),
      JSON.stringify(Array.from(new Set(toLazy.map(e => e[0])))
        .filter(f => f !== LAZY_ENTRY)));
  chk('the panel entry fetches nothing but declared lazy modules — it is an '
      + 'entry point, not a general loader',
      dynamic.filter(([f]) => f === LAZY_ENTRY)
        .every(([, t]) => t && LAZY.has(t)),
      JSON.stringify(dynamic.filter(([f, t]) => f === LAZY_ENTRY
        && !(t && LAZY.has(t))).map(e => String(e[1]))));
}

/* One owner of the visitor's confirmation card (audit 2026-12-25): the 3D page and the simplified
   studio each held a copy, and a note added to one was missing from the other. */
{
  const holders = Object.keys(mods).filter(f => /id="guestConfirm"|guestConfirmRows/.test(String(mods[f].code || mods[f].source || mods[f])));
  chk('the confirmation card is written in one module, used by both visitor pages',
      holders.join() === 'ui/guest-confirm-card.mjs'
      && ['ui/guest-workspace.js', 'ui/guest-software-studio.mjs'].every(f => /installConfirmCard\(/.test(String(mods[f].code || mods[f].source || mods[f]))),
      holders.join());
}

console.log('\n──────────────────────────────────────────────');
console.log('F-09 MODULE GRAPH: ' + pass + ' passed, ' + fail + ' failed');
if (fail) process.exit(1);
