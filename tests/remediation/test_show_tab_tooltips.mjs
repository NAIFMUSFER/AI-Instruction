// Launch round 4: the «العرض» tab's hints in plain Arabic.
// The visitor and the signed-in member open the same tab (public/index.html,
// #acsPanelShow). Round 3 (L3-17) made its visible words Arabic, but the hints a
// pointer or a screen reader reads were still bilingual: «حفظ صورة من العرض / Save a
// snapshot of the view», «… — Download the 3D model as a GLB file», «… — Clear data
// saved locally on this device». The rule for customer text: no English, no raw codes.
// This reads the shipped markup of the tab: every title, aria-label, aria-description
// and placeholder of a control the customer sees (not the developer-only tools, which
// .acs-dev-only hides on the public site) is Arabic with no Latin letter.
//
//     node tests/remediation/test_show_tab_tooltips.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';

const html = fs.readFileSync(new URL('../../public/index.html', import.meta.url), 'utf8').replace(/<!--[\s\S]*?-->/g, '');
const VOID = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr']);
const HINTS = ['title', 'aria-label', 'aria-description', 'placeholder'];

function showTabHints() {
  const start = html.indexOf('id="acsPanelShow"');
  assert.ok(start > 0, 'the «العرض» tab is in the page');
  const from = html.lastIndexOf('<', start);
  const tag = /<(\/?)([a-zA-Z][\w-]*)((?:[^>"']|"[^"]*"|'[^']*')*)>/g;
  tag.lastIndex = from;
  const stack = [], hints = [];
  for (let m; (m = tag.exec(html));) {
    const [whole, closing, name, attrs] = m;
    if (closing) {
      while (stack.length && stack.pop().name !== name.toLowerCase());
      if (!stack.length) break;            // the tab's own closing tag
      continue;
    }
    const dev = (stack.length && stack[stack.length - 1].dev) || /\bclass="[^"]*\bacs-dev-only\b/.test(attrs);
    const id = (attrs.match(/\bid="([^"]*)"/) || [])[1] || name;
    for (const key of HINTS) {
      const value = attrs.match(new RegExp('\\s' + key + '="([^"]*)"'));
      if (value) hints.push({id, key, value: value[1], dev});
    }
    if (!VOID.has(name.toLowerCase()) && !whole.endsWith('/>')) stack.push({name: name.toLowerCase(), dev});
  }
  return hints;
}

const hints = showTabHints();
const shown = hints.filter(h => !h.dev);
let passed = 0;
const failed = [];
function check(name, body) {
  try { body(); passed++; console.log('PASS: ' + name); }
  catch (error) { failed.push(name); console.log('FAIL: ' + name + ' — ' + String(error?.message || error).split('\n')[0].slice(0, 600)); }
}

check('the tab\'s customer controls are read, the developer-only ones set apart', () => {
  const ids = new Set(shown.map(h => h.id));
  for (const id of ['bGlb', 'bJson', 'bShot', 'acsSaveNow', 'acsExportBackup', 'acsClearLocal', 'acsRecoverBox', 'acsA11yOpen'])
    assert.ok(ids.has(id), id + ' is a customer control of the tab: ' + JSON.stringify([...ids]));
  assert.ok(hints.some(h => h.dev && h.id === 'acsDiagBtn'), 'the diagnostics button is developer-only');
  assert.ok(shown.length >= 12, 'every hint is read: ' + shown.length);
});

check('every hint a visitor or a member reads in «العرض» is plain Arabic', () => {
  const english = shown.filter(h => /[A-Za-z]/.test(h.value)).map(h => h.id + ' ' + h.key + '="' + h.value + '"');
  assert.deepEqual(english, [], 'English or codes in a hint of the tab');
  for (const h of shown) assert.match(h.value, /[؀-ۿ]/, h.id + ' ' + h.key + ' says something in Arabic');
});

check('the snapshot and the local copy keep what they say', () => {
  const of = (id, key) => shown.find(h => h.id === id && h.key === key)?.value;
  assert.equal(of('bShot', 'title'), 'حفظ صورة من العرض');
  assert.equal(of('bShot', 'aria-label'), 'حفظ صورة من العرض');
  assert.equal(of('acsClearLocal', 'title'), 'مسح البيانات المحفوظة محلياً على هذا الجهاز (يُطلَب تأكيد)');
  assert.equal(of('bGlb', 'aria-label'), 'تنزيل المجسّم ثلاثي الأبعاد في ملف تفتحه برامج التصميم والعرض');
});

console.log(`SHOW TAB TOOLTIPS: ${passed} passed, ${failed.length} failed`);
if (failed.length) { console.log('FAILED: ' + failed.join(' | ')); process.exitCode = 1; }
