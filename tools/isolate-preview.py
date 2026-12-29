#!/usr/bin/env python3
"""Restrict the generated Netlify preview to local guest mode. Run after build checks."""
import os
import re
from pathlib import Path

BRANCH = 'acs-staging-20261228'
PUBLIC = Path('public')
POLICY = """<meta http-equiv="Content-Security-Policy" content="connect-src 'self'; base-uri 'none'; form-action 'none'; object-src 'none'; frame-src 'none'">
<meta name="robots" content="noindex,nofollow,noarchive">"""
GUEST_API = """// Local preview: no backend, account callbacks or manual server overrides.
(function () {
  const url = new URL(location.href);
  for (const key of Array.from(url.searchParams.keys())) {
    if (!['guest', 'intro', 'project', 'new', 'example'].includes(key)) url.searchParams.delete(key);
  }
  url.hash = '';
  if (url.href !== location.href) history.replaceState(null, '', url.pathname + url.search);
  const empty = () => '';
  window.ACS_API = {
    contract: 'acs-api-base/1.0.0', configured: '', officialOrigin: '', officialOrigins: [],
    previewSignIn: 'https://acscube.com/?signin=1',
    base: empty, url: empty, host: empty, scheme: empty, source: () => 'preview',
    get override() { return ''; }, set override(value) {}
  };
  Object.defineProperty(window, 'ACS_SERVER', { get: empty, set: empty });
})();
"""
CSS = """
/* Local guest preview only. The API and sign-in paths are disabled independently. */
html body #login, html body #guestIntroInstall, html body a[href*="signin=1"]:not(.guest-open-designer),
html body #guestSoftwareDesignerWay { display:none !important; }
html body .guest-intro-actions { grid-template-columns: 1fr; }
html body #guestIntroTry { background:#075c53; color:white; border-color:#075c53; }
html body #acsGuestStatus::before, html body #guestFallbackTitle::before,
html body #guestSoftwareStudio h1::before { content:"معاينة ضيف · "; }
/* The only way out of the isolated site is an intentional visit to the
   official domain. Use the same controls in the full and fallback views. */
html body .guest-preview-route {
  display:grid; grid-template-columns:minmax(0,1fr); gap:9px;
  flex-basis:100%; padding:14px; margin:6px 0 12px; border-radius:12px;
  background:var(--ui-surface,#fff); color:var(--ui-text,#172c24);
  border:1px solid var(--ui-primary,#2a5849); text-align:start;
  box-sizing:border-box; overflow-wrap:anywhere; width:100%; min-width:0;
  line-height:1.55; font-size:15px;
}
html body .guest-preview-route :is(strong,p,small) {
  color:inherit; margin:0; font-size:inherit; line-height:inherit;
}
html body .guest-preview-route small { font-size:13px; }
html body .guest-preview-route p:empty,
body:has(#guestConfirm:not([hidden]) .guest-preview-route) #guestClarifications .guest-preview-route { display:none!important; }
html body :is(#guestClarifications,#guestConfirm) .guest-preview-route :is(button,a) {
  box-sizing:border-box; display:flex; align-items:center; justify-content:center;
  min-height:46px; width:100%; height:auto; padding:8px; margin:0;
  font-family:inherit; font-size:15px; font-weight:700;
  line-height:1.55; text-decoration:none; cursor:pointer; text-align:center;
  white-space:normal; border:1px solid #245548; border-radius:9px; color:#fff; background:#245548;
}
html body :is(#guestClarifications,#guestConfirm) .guest-preview-route a.guest-open-designer {
  color:#245548; background:#fff;
}
html body :is(#guestSoftwareStudio,#left) #guestClarifications .guest-preview-route button.guest-copy-brief {
  color:#fff; background:#245548;
}
html body :is(#guestSoftwareStudio,#left) #guestClarifications:has(.guest-preview-route) .cw-ask-start {
  background:var(--ui-surface,#fff); color:var(--ui-text,#172c24); border:1px solid currentColor;
}
html body .guest-preview-route :focus-visible { outline:3px solid #9c6615; outline-offset:2px; }
"""
NOTICE = """<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ACS Cube</title></head>
<body><h1>معاينة تجريبية للضيف فقط</h1>
<p>هذه الخدمة غير متاحة هنا. تعمل المسودات على هذا الجهاز فقط.</p>
<a href="/">العودة إلى المعاينة</a></body></html>"""


def replace_once(text, pattern, replacement):
    result, count = re.subn(pattern, replacement, text, flags=re.DOTALL)
    if count != 1:
        raise SystemExit(f'Preview isolation failed for {pattern!r} ({count} matches)')
    return result


def main():
    context = os.getenv('CONTEXT')
    if os.getenv('BRANCH') != BRANCH and not (
        context == 'deploy-preview' and os.getenv('HEAD') == BRANCH
    ):
        return
    if context not in ('branch-deploy', 'deploy-preview'):
        raise SystemExit('Refusing unexpected deployment context for the staging branch')
    boot = PUBLIC / 'app/boot'
    (boot / 'api-base.js').write_text(GUEST_API, encoding='utf-8')
    for name, variable in [('landing.js', 'guest'), ('engine-guard.js', 'guestEntry')]:
        path = boot / name
        code = replace_once(path.read_text(encoding='utf-8'), rf'var {variable}=[^;]+;', f'var {variable}=true;')
        if name == 'engine-guard.js':
            code = replace_once(code, r'var googleAlias="[^"]+";', 'var googleAlias="";')
            code = re.sub('التصميم بالذكاء الاصطناعي: [^<]+</p>', 'الحسابات معطلة في هذه المعاينة.</p>', code)
        path.write_text(code, encoding='utf-8')
    # Keep local account links disabled. The UI offers a separate, text-free
    # external link and a clipboard action only when the visitor needs them.
    decisions = PUBLIC / 'app/ui/brief-decisions.mjs'
    hints = decisions.read_text(encoding='utf-8')
    for old, new in (
        ('احتفظ بالعدد الذي طلبته وتابع في حسابك، أو عدّل الوصف.', 'لن نغيّر العدد الذي طلبته تلقائيًا. يمكنك تعديل الوصف لتجربة المسودة المحلية.'),
        ('ينتقل نص الوصف فقط. تأكّد من ذكر المقاسات وعدد الأدوار فيه قبل الدخول.', 'تأكّد من ذكر المقاسات وعدد الأدوار في الوصف.'),
        ('تابع بوصفك في حسابك أو عدّل الوصف قبل الرسم على جهازك.', 'عدّل الوصف قبل الرسم على جهازك. لن نستبدل طلبك بمثال جاهز.'),
    ):
        hints = replace_once(hints, re.escape(old), new)
    decisions.write_text(hints, encoding='utf-8')
    apartment = PUBLIC / 'app/core/local-apartment.mjs'
    code = apartment.read_text(encoding='utf-8')
    code = replace_once(code, re.escape('، أو سجّل مجانًا ليقرأ المصمم بالذكاء الاصطناعي كلامك كما كتبته.'), '.')
    apartment.write_text(code, encoding='utf-8')
    for name in ('guest-workspace.js', 'guest-software-studio.mjs', 'guest-confirm-card.mjs'):
        path = PUBLIC / 'app/ui' / name
        code = path.read_text(encoding='utf-8')
        code = re.sub("لتصميم هذا المبنى سجّل مجانًا[^']+", 'المصمم المتصل غير متاح في المعاينة.', code)
        code = re.sub("تنفيذ الملاحظات بالذكاء الاصطناعي يكون من حسابك[^']+", 'التعديل بالذكاء الاصطناعي غير متاح في المعاينة.', code)
        code = code.replace(' أو «صمّم بمقاساتي»', '').replace(' أو «تابع مع المصمم»', '')
        code = code.replace('لتصميم فيلا، اكتب وصفك ثم سجّل مجانًا.', 'تصميم فيلا مخصّصة غير متاح في هذه المعاينة.')
        code = code.replace('تتوفر خدمة الذكاء في مساحة الحساب.', 'التعديل بالذكاء الاصطناعي غير متاح في المعاينة.')
        path.write_text(code, encoding='utf-8')
    css = PUBLIC / 'app/styles/app.css'
    css.write_text(css.read_text(encoding='utf-8') + CSS, encoding='utf-8')
    (PUBLIC / 'robots.txt').write_text('User-agent: *\nDisallow: /\n', encoding='utf-8')
    for page in sorted(PUBLIC.rglob('*.html')):
        name = page.relative_to(PUBLIC).as_posix()
        html = NOTICE if name in ('admin/index.html', 'install/index.html') else page.read_text(encoding='utf-8')
        html = replace_once(html, r'(<head>\s*<meta charset=[^>]+>)', r'\1' + '\n' + POLICY)
        html = html.replace('<title>', '<title>معاينة ضيف · ')
        if name == 'index.html':
            html = replace_once(html, r'(<h1 id="guestIntroTitle">).*?</h1>', r'\1معاينة تجريبية <span>للضيف فقط</span></h1>')
            html = replace_once(html, r'(<p class="guest-intro-lead">).*?</p>', r'\1جرّب وصف عمارة أو مستودع على جهازك. الحسابات والحفظ السحابي غير متاحين في هذه المعاينة.</p>')
            html = replace_once(html, r'(<p id="guestIntroTrial"[^>]*>).*?</p>', r'\1المسودات محلية. لا تستخدم بيانات عملاء حقيقية.</p>')
            html = re.sub(r'<meta property="og:[^>]+>', '', html).replace('https://acs-engine.onrender.com', '')
            html = html.replace('<link rel="manifest" href="/manifest.webmanifest" />', '')
            html = html.replace('مجاني خلال الإطلاق التجريبي', 'معاينة محلية معزولة')
        else:
            html = html.replace('href="/?signin=1"', 'href="/"').replace('رجوع لتسجيل الدخول', 'رجوع للمعاينة')
        page.write_text(html, encoding='utf-8')
    print('Verified build restricted to local guests on', BRANCH)


if __name__ == '__main__':
    main()
