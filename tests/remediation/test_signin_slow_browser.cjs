'use strict';
// A page file that hangs: the sign-in card must not stay on «جارٍ تجهيز تسجيل الدخول…» for good. The shipped page in
// a real Chromium, with one module held back and the page's clock moved on. No account and no network is used.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const PW = require('../../tools/pw_chromium.js');
const {PUB, SIZES, guestContext, press} = require('./lib_guest_browser.cjs');
const SLOW = 'الصفحة ما زالت تُحمّل، وقد يكون الاتصال بطيئًا. انتظر قليلًا أو أعد المحاولة. إعادة المحاولة';
// Only the site's own address signs people in; every request to it is answered from this copy.
const KEPT = 'الصفحة ما زالت تُحمّل، وقد يكون الاتصال بطيئًا. انتظر ولا تُعد تحميل الصفحة، حتى لا يضيع دخولك.';
const origin = /OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB, 'app/boot/api-base.js'), 'utf8'))[1];

async function held(browser, size, act, address = '/?signin=1') {
  const {context} = await guestContext(browser, size, origin, {locale: 'ar-SA', serviceWorkers: 'block'});
  const page = await context.newPage(), errors = [], waiting = [];
  page.on('pageerror', e => errors.push(e.message));
  let hold = true, opened = 0;
  await context.route(/\/app\/main\.js(\?|$)/, route => hold ? new Promise(go => waiting.push(() => { route.fallback(); go(); })) : route.fallback());
  await page.route(origin + '/?signin=1', route => { opened++; return route.fallback(); });
  await page.clock.install();
  await page.goto(origin + address, {waitUntil: 'commit'});
  await page.waitForSelector('#acsAuthEmailToggle');
  const status = async () => (await page.locator('#acsAuthStatus').innerText()).replace(/\s+/g, ' ').trim();
  await act({page, status, release: () => { hold = false; waiting.splice(0).forEach(go => go()); }, let: () => { hold = false; }, opened: () => opened});
  assert.deepEqual(errors, []);
  waiting.splice(0).forEach(go => go());
  await context.close();
}

(async () => {
  const browser = await PW.launch();
  try {
    for (const size of SIZES) {
      const name = size.name;
      await held(browser, size, async ({page, status, release}) => {
        await press(page, size, '#acsAuthEmailToggle');
        assert.equal(await status(), 'جارٍ تجهيز تسجيل الدخول…');
        await page.clock.fastForward(14000);
        assert.equal(await status(), 'جارٍ تجهيز تسجيل الدخول…', 'a slow page is not told at once');
        await page.clock.fastForward(2000);
        assert.equal(await status(), SLOW);
        const box = await page.locator('#acsAuthAgain').boundingBox(), wide = await page.evaluate(() => document.documentElement.scrollWidth);
        assert.ok(box.height >= 44 && box.x >= 0 && box.x + box.width <= size.viewport.width && wide <= size.viewport.width, JSON.stringify({box, wide}));
        await page.fill('#lgEmail', 'someone@example.com');
        assert.ok(await page.locator('#lgGo').isDisabled(), 'nothing can be sent yet');
        release();                                          // the file arrives after all
        await page.waitForFunction(() => !document.getElementById('lgGo').disabled, null, {polling: 200});
        assert.equal(await status(), '');
        assert.equal(await page.inputValue('#lgEmail'), 'someone@example.com', 'what he typed stays');
        await page.clock.fastForward(60000);
        assert.equal(await status(), '', 'and it is not said again');
      });
      console.log('PASS ' + name + ': the wait is said, and goes away when the file arrives');
      await held(browser, size, async ({page, status, let: open, opened}) => {
        await page.clock.fastForward(16000);
        assert.equal(await status(), SLOW, 'said to one who pressed nothing too');
        await press(page, size, '#acsAuthEmailToggle');
        assert.equal(await status(), SLOW, 'and it stays when he opens the email fields');
        open();
        await press(page, size, '#acsAuthAgain');
        await page.waitForFunction(() => !document.getElementById('acsAuthAgain') && document.readyState === 'complete', null, {polling: 200});
        assert.equal(opened(), 2, 'another try opens the page again');
        await press(page, size, '#acsAuthEmailToggle');
        assert.equal(await status(), '');
        assert.ok(await page.locator('#lgGo').isEnabled());
      });
      console.log('PASS ' + name + ': another try opens a page that works');
      for (const address of ['/?signin=1#access_token=a&refresh_token=b&type=recovery', '/?signin=1#error=access_denied', '/?code=11111111-1111-4111-8111-111111111111'])
        await held(browser, size, async ({page, status, release}) => {
          await page.clock.fastForward(16000);
          assert.equal(await status(), KEPT, address + ': what this page alone holds is lost by opening it again');
          assert.equal(await page.locator('#acsAuthAgain').count(), 0);
          release();
          await page.waitForFunction(text => document.getElementById('acsAuthStatus').textContent !== text, KEPT, {polling: 200});
        }, address);
      console.log('PASS ' + name + ': one who came by a one-use link is asked to wait, not to try again');
    }
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exit(1); });
