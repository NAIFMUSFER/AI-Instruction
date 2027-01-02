// Final QA 2026-12-08 (FM-5): a slow phone drew the sign-in card, then nothing, then a
// loading card, and the visitor's landing only with the 3D studio, 18–20 s in. The landing
// is now written in index.html and drawn with the first paint; boot/landing.js decides in
// <head> whether the page is a visitor's (html.acs-guest-boot) and a first visit
// (html.acs-landing). test_landing_first_paint.cjs drives it in a browser.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const read = file => fs.readFileSync(new URL('../../' + file, import.meta.url), 'utf8');
const shell = read('public/index.html'), landing = read('public/app/boot/landing.js');
const guard = read('public/app/boot/engine-guard.js'), guest = read('public/app/ui/guest-workspace.js');
const app = read('public/app/styles/app.css'), guestCss = read('public/app/styles/guest-workspace.css');

// One rule in three files: the key names are the same.
const key = (source, name) => new RegExp(name + '\\s*=\\s*["\']([^"\']+)["\']').exec(source)?.[1];
for (const name of ['SESSION_KEY', 'RECOVERY_KEY']) assert.equal(key(landing, name), key(guard, name), name);
for (const name of ['INTRO_KEY', 'INTRO_LEFT', 'PROJECT_HINT']) assert.equal(key(landing, name), key(guest, name), name);
console.log('PASS boot/landing.js reads the same keys as engine-guard.js and guest-workspace.js');

// Who sees what, decided before the body is drawn.
function decide(url, {local = {}, session = {}} = {}) {
  const classes = new Set(), head = [], listeners = {}, page = {removed: false};
  const card = {parentNode: {removeChild() { page.removed = true; }}};
  const storage = data => ({get length() { return Object.keys(data).length; }, key: i => Object.keys(data)[i] ?? null,
    getItem: k => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); }});
  const u = new URL(url);
  const context = {window: {}, location: {search: u.search, hash: u.hash, hostname: u.hostname},
    URLSearchParams, localStorage: storage({...local}), sessionStorage: storage({...session}),
    document: {documentElement: {classList: {add: c => classes.add(c), remove: c => classes.delete(c)}},
      head: {appendChild: node => head.push(node)}, readyState: 'loading',
      addEventListener(type, fn) { (listeners[type] ||= []).push(fn); }, removeEventListener() {},
      createElement: () => ({setAttribute(k, v) { this[k] = v; }}),
      getElementById: id => (id === 'guestIntro' && !page.removed ? card : null)}};
  context.document.documentElement.classList.contains = c => classes.has(c);
  vm.runInNewContext(landing, context);
  // The HTML is parsed: a card that is not drawn on this visit is taken out of the page.
  context.document.readyState = 'interactive';
  for (const fn of listeners.readystatechange || []) fn();
  assert.equal(!page.removed, classes.has('acs-landing'), url + ': the card stays in the page only when it is drawn');
  return {guest: classes.has('acs-guest-boot'), landing: classes.has('acs-landing'),
    preload: head.map(node => node.rel + ':' + node.as + ':' + node.fetchpriority).join()};
}
const site = 'https://acs.example.test/';
assert.deepEqual(decide(site), {guest: true, landing: true, preload: 'preload:image:high'}, 'a first visit to «/»');
assert.deepEqual(decide(site + '?guest=1'), {guest: true, landing: false, preload: ''}, 'our own link opens straight in');
assert.deepEqual(decide(site + '?example=apartment-20x25'), {guest: true, landing: false, preload: ''});
assert.deepEqual(decide(site + '?intro=1'), {guest: true, landing: true, preload: 'preload:image:high'}, 'the preview');
// «الرئيسية» on the site's other pages is «/?intro=1» (outside check 2026-12-29): always the first page.
assert.deepEqual(decide(site + '?intro=1', {local: {acs_intro_seen_v3: '1', acs_guest_has_project_v2: '1'}, session: {acs_intro_left_v2: '1'}}),
  {guest: true, landing: true, preload: 'preload:image:high'}, 'after an earlier visit, left in this one, with a project saved');
assert.deepEqual(decide(site + '?intro=1', {local: {acs_supabase_session_v1: '{}'}}), {guest: false, landing: false, preload: ''}, 'a signed-in customer keeps his workspace');
assert.deepEqual(decide(site + '?signin=1'), {guest: false, landing: false, preload: ''}, 'sign-in draws its card');
assert.deepEqual(decide(site + '?studio=1'), {guest: false, landing: false, preload: ''}, 'a customer\'s model tools are left to engine-guard.js');
assert.deepEqual(decide(site + '?code=abc'), {guest: false, landing: false, preload: ''}, 'a Google sign-in callback');
assert.deepEqual(decide(site + '#refresh_token=x'), {guest: false, landing: false, preload: ''}, 'an e-mail link callback');
assert.deepEqual(decide(site + '#access_token=x'), {guest: false, landing: false, preload: ''}, 'an incomplete e-mail link opens account help');
assert.deepEqual(decide(site, {local: {acs_supabase_session_v1: '{}'}}), {guest: false, landing: false, preload: ''}, 'a signed-in customer');
assert.deepEqual(decide(site, {local: {acs_password_recovery_v1: '{}'}}), {guest: false, landing: false, preload: ''});
assert.deepEqual(decide('http://localhost:8080/'), {guest: false, landing: false, preload: ''}, 'local development');
assert.deepEqual(decide(site, {local: {acs_intro_seen_v3: '1', acs_guest_has_project_v2: '1'}}), {guest: true, landing: false, preload: ''}, 'a visitor with a project');
assert.deepEqual(decide(site, {local: {acs_intro_seen_v3: '1', acs_guest_has_project_v2: '0'}}), {guest: true, landing: true, preload: 'preload:image:high'}, 'a visitor with no project lands on it again');
assert.deepEqual(decide(site, {session: {acs_intro_left_v2: '1'}}), {guest: true, landing: false, preload: ''}, 'left in this visit');
console.log('PASS the landing is drawn for a visitor\'s first visit only (and otherwise taken out of the page), and the sign-in card never for a visitor');

// engine-guard.js decides; it corrects the guess and drops the landing from a customer's page.
assert.ok(guard.includes('if(guestEntry)root.classList.add("acs-guest-boot");'));
assert.ok(guard.includes('else{root.classList.remove("acs-guest-boot","acs-landing");var landing=document.getElementById("guestIntro");if(landing)landing.remove();}'));
console.log('PASS engine-guard.js corrects a wrong guess');

// The page: the script first in <head>, the landing right after the skip links, its
// pictures lazy and sized, no style attribute; one copy of its words (not in the studio).
const headPart = shell.slice(0, shell.indexOf('</head>'));
assert.ok(headPart.includes('<script src="/app/boot/landing.js"></script>'));
assert.ok(headPart.indexOf('/app/boot/landing.js') < headPart.indexOf('/app/styles/app.css'), 'before the stylesheet: it waits for nothing');
assert.match(shell, /<a class="acs-skip" href="#acsA11yOpen">[^<]*<\/a>\n<!-- ===== THE VISITOR'S LANDING[\s\S]*?-->\n<main id="guestIntro" class="guest-intro" aria-labelledby="guestIntroTitle">/);
const hero = shell.slice(shell.indexOf('<main id="guestIntro"'), shell.indexOf('<!-- ===== END THE VISITOR\'S LANDING'));
assert.match(hero, /<nav aria-label="خيارات بدء المشروع">[\s\S]*?guestIntroBrief[\s\S]*?guestIntroTry[\s\S]*?guestIntroStart[\s\S]*?guestIntroSample[\s\S]*?<\/nav>/);
assert.match(shell, /id="login" role="main" aria-labelledby="acsAuthTitle"/);
assert.match(shell, /<nav class="auth-privacy" aria-label="[^"]+">[\s\S]*?href="\/privacy.html#contact"/);
const images = hero.match(/<img\b[^>]*>/g);
assert.equal(images.length, 2);
for (const image of images) assert.match(image, /loading="lazy"[\s\S]*decoding="async"/), assert.match(image, /width="\d+" height="\d+"/);
assert.doesNotMatch(hero, /\sstyle\s*=|<script/);
assert.equal((shell.match(/id="guestIntroTitle"/g) || []).length, 1);
assert.doesNotMatch(guest, /guestIntroTitle">|card\.innerHTML = `\s*<button id="guestIntroClose"/, 'the studio adopts the card; it does not write a second copy');
assert.ok(guest.includes('early?.adopt?.();'));
console.log('PASS the landing is written once, in index.html, right after the skip links');

// The styles: in app.css (read before the body is drawn); before entry, a visitor's
// landing and loading card show and the sign-in card does not.
assert.match(app, /body:not\(\.acs-entered\)>:not\(#login\):not\(script\):not\(link\):not\(#acsLiveRegion\):not\(#guestIntro\):not\(#acsGuestFallback\)\{visibility:hidden\}/);
assert.ok(app.includes('html:not(.acs-landing) #guestIntro{display:none!important}'));
assert.ok(app.includes('html.acs-guest-boot body:not(.acs-entered)>#login{display:none}'));
assert.ok(app.includes('body.acs-guest-fallback-active>#guestIntro{z-index:46}'));
assert.ok(app.includes('.guest-intro {') && !guestCss.includes('.guest-intro {'), 'the landing\'s rules moved to app.css');
assert.ok(guestCss.includes('body.acs-guest-fallback-active>:not(#acsGuestFallback):not(#guestIntro):not(script):not(link){visibility:hidden!important;pointer-events:none!important}'));
console.log('PASS app.css draws the landing and the loading card before entry, and no sign-in card for a visitor');
