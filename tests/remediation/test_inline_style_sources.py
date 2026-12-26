#!/usr/bin/env python3
# ==============================================================================
# tests/remediation/test_inline_style_sources.py
#
# العقد: **الوثيقة المخدومة لا تحمل تنسيقاً في العلامة — ولا مصدرَ واحد في
#         شيفرة التطبيق يعيده إليها.**
#
# ما أوجب هذا الملفّ — بقياسٍ في Chromium حقيقيّ
# ---------------------------------------------
# الوظيفة الثالثة على GitHub Actions أسقطت مجموعتين بالقياس نفسه:
#
#   tests/deploy/verify_page_boot.js
#     ✗ no element carries a style= attribute …                        [11,0]
#   tests/remediation/test_accessibility.js
#     ✗ no <style> block and no style= attribute survive …
#       {"styleBlocks":0,"inlineStyleAttrs":11,"inlineHandlers":[]}
#
# وصفر خرقِ سياسة في الحالتين: السياسة لم تُخرَق قطّ، لأن إسناد CSSOM لا تحكمه
# style-src (مقيسٌ في test_csp_style_architecture.js §١). لكنّ الإسناد
# **يُسلسِل نفسه** في سمة style، فتبقى الوثيقة المخدومة تحمل تنسيقاً في
# العلامة — وهو ما تمنعه معمارية أصناف المنفعة المعلنة.
#
# المصدران، مُحدَّدان بالقياس لا بالتخمين (أُقلعت public/ تحت السياسة
# الإنتاجية نفسها في Chromium حقيقيّ، وعُدّت العناصر الحاملة للسمة):
#
#   ١٠ × <i style="background: rgb(…)">   ← لوحة الألوان COLOR_SWATCH
#        public/app/ui/workspace-ui-wiring.js — عشرة ألوان **ثابتة** معلنة في
#        المصدر، لا بيانات مستخدم. صارت أصنافاً .acs-sw-01 … .acs-sw-10.
#    ١ × <canvas style="width:…px;height:…px">
#        كتبه three.js من renderer.setSize(w,h) لأن الوسيط الثالث updateStyle
#        كان متروكاً لقيمته الضمنية true. المستودع يمرّر false في أربعة مواضع
#        أخرى أصلاً؛ وُحِّد، وصار قياس الكانفس من #app > canvas.
#
# ما ليس في نطاق هذا الملفّ، وسببه
# --------------------------------
# إسنادات إظهار/إخفاء مشروطة (el.style.display في مسارات الدخول والنوافذ) لا
# تُدان هنا: هي حالة واجهة لحظية لا تنسيقاً ثابتاً، ولا تنفَّذ في الحالة التي
# تقيسها المجموعتان أعلاه. وإن نُفِّذت يوماً في تلك الحالة فسيسقط القياس الحيّ
# نفسه — فالبوّابة الحقيقية هناك، وهذا الملفّ يحرس المصدرين المُثبَتين.
# ==============================================================================
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
APP = os.path.join(ROOT, "public", "app")
CSS = os.path.join(APP, "styles", "app.css")
WIRING = os.path.join(APP, "ui", "workspace-ui-wiring.js")
SCENE = os.path.join(APP, "render", "scene.js")

_p = _f = 0


def chk(name, cond, detail=""):
    global _p, _f
    if cond:
        _p += 1
        print("  ✓", name)
    else:
        _f += 1
        print("  ✗", name, ("\n      " + str(detail)) if detail else "")


def rd(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def shipped_js():
    out = {}
    for base, dirs, files in os.walk(APP):
        dirs[:] = [d for d in dirs if d != "vendor"]
        for f in files:
            if f.endswith(".js"):
                p = os.path.join(base, f)
                out[os.path.relpath(p, ROOT)] = rd(p)
    return out


def code_only(src):
    """يحذف تعليقات /* */ و // — العقد على ما يُنفَّذ لا على شرحه."""
    out, i, n = [], 0, len(src)
    while i < n:
        two = src[i:i + 2]
        if two == "/*":
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif two == "//":
            j = src.find("\n", i)
            i = n if j < 0 else j
        else:
            out.append(src[i])
            i += 1
    return "".join(out)


# إسنادُ لونٍ إلى عنصر عبر CSSOM — الصنف الذي أنتج العشرة.
PAINT = re.compile(r"\.style\.(background|backgroundColor|borderColor)\s*=")
# نداءُ setSize على **محرّك العرض** بوسيطين فقط — الذي أنتج الحادي عشر.
# التضييق مقصود ومُدقَّق أدناه: EffectComposer.setSize(w,h) توقيعٌ بوسيطين لا
# ثالث له ولا يمسّ العلامة، فإدانتُه كانت ستكون خطأً في العقد لا عطلاً في
# الشيفرة — وهو ما أظهره هذا الاختبار نفسه عند كتابته.
RENDERER_SETSIZE = re.compile(r"\brenderer\.setSize\(")
ANY_SETSIZE = re.compile(r"\b([A-Za-z_$][\w$]*)\.setSize\(")

SRC = shipped_js()
css = rd(CSS)

print("== أ · لا مصدر يعيد كتابة اللون في العلامة ==")
painters = sorted(f for f, s in SRC.items() if PAINT.search(code_only(s)))
chk("there are shipped modules to check at all", len(SRC) > 10, len(SRC))
chk("NO shipped module paints an element through el.style.background — the "
    "palette colours are static and belong in the stylesheet",
    not painters, painters)

print("\n== ب · الأصناف موجودة وتطابق القائمة ترتيباً ولوناً ==")
wiring = rd(WIRING)
member = rd(os.path.join(APP, "ui", "model-tools.mjs"))
shown = rd(os.path.join(APP, "ui", "shown-design.mjs"))
palette = rd(os.path.join(APP, "ui", "finish-palette.mjs"))
chk("both viewers import the shared swatches and class mapping", all(
    "import { COLOR_SWATCH, swatchClass } from './finish-palette.mjs'" in source
    and "const COLOR_SWATCH=" not in source for source in (wiring, member))
    and "import { swatchClass } from './finish-palette.mjs'" in shown)
chk("palette and member tools paint no inline backgrounds",
    not any(PAINT.search(code_only(source)) for source in (member, shown, palette)))
m = re.search(r"const COLOR_SWATCH\s*=\s*\[(.*?)\];", palette, re.S)
chk("COLOR_SWATCH is still the single declared palette", m is not None)
hexes = re.findall(r"'(#[0-9a-fA-F]{6})'", m.group(1)) if m else []
chk("it declares thirty distinct colours", len(hexes) == len(set(hexes)) == 30, len(hexes))
tokens = dict(re.findall(r"--finish-(\d\d):(#[0-9a-fA-F]{6});", css))
mapping = re.findall(r"\.acs-sw-(\d\d)\{background:var\(--finish-(\d\d)\)\}", css)
chk("each swatch references its own root token", len(tokens) == 30 and all(i == token for i, token in mapping))
classes = [(i, tokens.get(token)) for i, token in mapping]
chk("app.css defines exactly one class per declared colour",
    len(classes) == len(hexes), "%d classes / %d colours"
    % (len(classes), len(hexes)))
chk("and each class carries the colour at the SAME index — the list and the "
    "stylesheet cannot drift apart silently",
    [c for _, c in classes] == hexes
    and [n for n, _ in classes] == ["%02d" % (i + 1) for i in range(len(hexes))],
    str(classes[:3]) + " vs " + str(hexes[:3]))
chk("the mapping is computed in ONE place (swatchClass) rather than spelled "
    "out at each call site", "function swatchClass(ix)" in palette
    and "swatchClass(i)" in member
    and [len(re.findall(r"className\s*=\s*swatchClass\(ix\)", source)) for source in (wiring, shown)] == [1, 1],
    [len(re.findall(r"className\s*=\s*swatchClass\(", source)) for source in (wiring, shown)])

print("\n== ج · الكانفس يُقاس من ورقة الأنماط لا من العلامة ==")
def _args(src, at):
    return src[at:].split(")")[0]


renderer_calls, other_receivers = [], {}
for f, src in SRC.items():
    code = code_only(src)
    for call in RENDERER_SETSIZE.finditer(code):
        renderer_calls.append((f, _args(code, call.end())))
    for call in ANY_SETSIZE.finditer(code):
        recv = call.group(1)
        if recv != "renderer":
            other_receivers.setdefault(recv, []).append(f)

chk("there are renderer.setSize() calls to audit", len(renderer_calls) >= 3,
    len(renderer_calls))
bad_setsize = [f + ": renderer.setSize(" + a.strip()[:60] + ")"
               for f, a in renderer_calls if a.count(",") < 2]
chk("every renderer.setSize() in shipped code passes updateStyle explicitly — "
    "its default is true, and true is what wrote style= onto the canvas",
    not bad_setsize, bad_setsize)
chk("and every one of them passes false",
    all("false" in a for _, a in renderer_calls),
    [a for _, a in renderer_calls])
# التضييق على المتلقّي `renderer` ليس ثغرة تُترك بلا حساب: كل متلقٍّ آخر
# يُسمَّى هنا، فمن أضاف محرّك عرضٍ باسمٍ ثانٍ ظهر في هذا التوكيد فوراً.
chk("and every OTHER .setSize() receiver in shipped code is a post-processing "
    "object whose setSize takes (w, h) only and never touches the DOM — the "
    "narrowing above is audited, not assumed",
    set(other_receivers) <= {"composer", "c"},
    {k: sorted(set(v)) for k, v in other_receivers.items()})
chk("the stylesheet sizes the canvas instead", 
    re.search(r"#app\s*>\s*canvas\{[^}]*width:100%[^}]*height:100%", css)
    is not None,
    [ln for ln in css.splitlines() if "canvas" in ln][:3])

print("\n== ج٢ · الكانفس مِلكُ التطبيق لا مِلكُ المحرّك ==")
# الوسيط الثالث في setSize لم يكن كافياً: حين لا يُمرَّر `canvas` إلى
# WebGLRenderer ينشئه المحرّك عبر createCanvasElement() الذي يكتب
# style.display='block' على العنصر — مسارٌ آخر تماماً لا يمرّ بـsetSize.
# قِيس على الشجرة كما هي على origin: inlineStyleAttrs = 1، والعنصر:
#     <canvas style="display: block;">
# تمريرُ العنصر يجعل المحرّك لا يلمس تنسيقه إطلاقاً.
scene = rd(SCENE)
ctor = re.search(r"new\s+THREE\.WebGLRenderer\(\{([^}]*)\}", code_only(scene))
chk("the renderer is still constructed in one place", ctor is not None)
chk("and it is handed a canvas the application created — so three.js never "
    "runs createCanvasElement() and never owns the element's style",
    ctor is not None and re.search(r"\bcanvas\b", ctor.group(1)) is not None,
    ctor.group(1)[:80] if ctor else "")
chk("the application really creates that element itself",
    re.search(r"const\s+canvas\s*=\s*document\.createElement\('canvas'\)",
              code_only(scene)) is not None)
chk("no other shipped module constructs a renderer that could re-introduce it",
    sum(len(re.findall(r"new\s+THREE\.WebGLRenderer\(", code_only(v)))
        for v in SRC.values()) == 1,
    [f for f, v in SRC.items()
     if "new THREE.WebGLRenderer(" in code_only(v)])

# والكعب الذي يقيس به هذا المستودع محلياً يجب أن يعكس السلوكين المرئيَّين في
# DOM، وإلا عاد يعدّ ١٠ بينما CI يعدّ ١١ — وهو ما حدث فعلاً.
PROBE = os.path.join(HERE, "csp_browser_probe.js")
probe = rd(PROBE)
chk("the TEST-ONLY three.js stub mirrors createCanvasElement's "
    "style.display='block' — otherwise the local probe under-reports what CI "
    "measures", "this.domElement.style.display = 'block'" in probe)
chk("and it honours setSize's updateStyle argument the same way",
    "setSize(w, h, updateStyle)" in probe
    and "if (updateStyle === false" in probe)
chk("and it still yields the canvas to an explicit canvas option, exactly as "
    "the real renderer does", "if (o.canvas)" in probe)

print("\n== ج٣ · OrbitControls: touch-action من ورقة الأنماط لا من العلامة ==")
# بعد إزالة العشرة والكانفس بقي واحد — قِيس على origin (54cc876) وبكعبٍ أمين:
#     <canvas style="touch-action: none;">
# يكتبه مُنشئ OrbitControls عبر CSSOM (domElement.style.touchAction='none').
# السلوك نفسه تحمله القاعدة في app.css، وتُزال السمة المُسلسَلة بعد الإنشاء —
# بقراءةٍ قبل الإزالة، لأن Blink يُسلسِل السمة كسولاً وإزالتُها وهي غير
# مُسلسَلة تترك `style=""` (مقيس: set→remove ⇒ hasAttribute=true؛
# set→get→remove ⇒ false).
after_orbit = wiring.split("new OrbitControls(camera,renderer.domElement)")[1][:900]
chk("the stylesheet carries touch-action:none for the canvas",
    re.search(r"#app\s*>\s*canvas\{[^}]*touch-action:none", css) is not None)
chk("right after OrbitControls is constructed the serialized style attribute is "
    "synchronised then removed — in that order",
    0 <= after_orbit.find("renderer.domElement.getAttribute('style')")
    < after_orbit.find("renderer.domElement.removeAttribute('style')"))
chk("the TEST-ONLY OrbitControls stub writes touchAction like the real one, so "
    "the local probe cannot under-count again",
    "dom.style.touchAction = 'none'" in probe)

print("\n== د · شواهد سالبة: الكواشف تُدين الأسطر التي أُصلحت بعينها ==")
chk("the paint detector fires on the exact line that produced the ten",
    bool(PAINT.search("const i=document.createElement('i'); i.style.background=hx;")))
chk("it is not fooled by a mere mention inside a comment",
    not PAINT.search(code_only("/* i.style.background=hx */\n")))
_old = "renderer.setSize(innerWidth,innerHeight);"
_head = _old[_old.index("(") + 1:_old.index(")")]
chk("the setSize detector fires on the exact two-argument call that produced "
    "the eleventh", _head.count(",") < 2, _head)
chk("and it accepts the three-argument form the repository already used "
    "elsewhere", "renderer.setSize(w,h,false)".split("(")[1].count(",") == 2)
_ctor_old = "new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})"
chk("the canvas-ownership detector fires on the exact constructor that let "
    "three.js create and style the element",
    re.search(r"\bcanvas\b",
              re.search(r"\{([^}]*)\}", _ctor_old).group(1)) is None)

print("\n== هـ · رسوم SVG المخدومة لا تحمل تنسيقاً في العلامة ==")
# الملفّ المفتوح وحده في المتصفّح (رابط «افتح اللوحة كاملة») وثيقةٌ مستقلّة
# تحكمها سياسة style-src 'self' نفسها: كتلة <style> داخله وسمة style= تُحجبان،
# فتُرسم اللوحة سوداء (قِيس في Chromium: ١٠ خروقات، والصورة كلها داكنة). سمات
# العرض (fill= و stroke= …) ليست تنسيقاً في العلامة فلا تحجبها السياسة.
PUBLIC = os.path.join(ROOT, "public")
STYLED_SVG = re.compile(r"<style\b|\sstyle\s*=", re.I)


def served_svgs():
    out = []
    for base, dirs, files in os.walk(PUBLIC):
        dirs[:] = [d for d in dirs if d != "vendor"]
        out += [os.path.join(base, f) for f in files if f.lower().endswith(".svg")]
    return sorted(out)


svgs = served_svgs()
chk("there are served SVG drawings to check (the villa sheet among them)",
    any(p.endswith(os.path.join("showcase", "villa-plan.svg")) for p in svgs),
    [os.path.relpath(p, ROOT) for p in svgs][:5])
styled = [os.path.relpath(p, ROOT) for p in svgs if STYLED_SVG.search(rd(p))]
chk("NO served SVG under public/ carries a <style> block or a style= attribute "
    "— the CSP blocks both when the file is opened on its own", not styled, styled)
chk("the SVG detector fires on the exact markup that rendered the sheet black",
    bool(STYLED_SVG.search("<svg><style>text{font-family:x}</style></svg>"))
    and bool(STYLED_SVG.search('<rect style="fill:#fff"/>')))
chk("and it lets presentation attributes through",
    not STYLED_SVG.search('<rect fill="#fff" stroke="#111" font-family="x"/>'))

print("\n" + "─" * 62)
print("INLINE STYLE SOURCES: %d passed, %d failed" % (_p, _f))
sys.exit(1 if _f else 0)
