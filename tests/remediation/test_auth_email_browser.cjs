'use strict';
// Shipped HTML/CSP and real Chromium forms. Only the HTTPS gateway and the two
// email landing URLs are simulated. No mailbox, account or network is used.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const PW = require('../../tools/pw_chromium.js');
const {PUB, SIZES, guestContext, press} = require('./lib_guest_browser.cjs');
const config = fs.readFileSync(path.join(PUB, 'app/boot/api-base.js'), 'utf8');
const site = /OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(config)[1];
const alias = /"(https:\/\/[a-z0-9-]+\.netlify\.app)"/.exec(config)[1];
const api = /CONFIGURED_BASE\s*=\s*"([^"]+)"/.exec(config)[1];
const initial = 'fixture-password', changed = 'fixture-new-password';

async function emailJourney(browser, size, origin, email) {
  const {context, backend} = await guestContext(browser, size, origin, {locale:'ar-SA', serviceWorkers:'block'});
  context.setDefaultTimeout(90000);
  const calls = [], errors = [];
  const user = {id:'fixture-user', email};
  const project = {id:'fixture-project', name:'مشروع اختبار'};
  let password, confirmed = false, retry = false;
  const session = {access_token:'verified-access', refresh_token:'rotated-refresh', expires_in:3600, user};
  const headers = {'access-control-allow-origin':origin, 'access-control-allow-headers':'content-type,accept,authorization',
    'access-control-allow-methods':'GET,POST,OPTIONS'};
  await context.route(api + '/**', async route => {
    const req = route.request(), url = new URL(req.url()), endpoint = url.pathname;
    const reply = (json, status=200) => route.fulfill({headers, status, json});
    const fail = (status, code, message) => reply({ok:false, error:{code, message}}, status);
    if (req.method() === 'OPTIONS') return route.fulfill({status:204, headers});
    if (endpoint === '/health') return reply({ok:true, api_key_configured:true});
    const body = req.postDataJSON(), auth = req.headers().authorization;
    calls.push(endpoint);
    try {
      assert.equal(req.method(), 'POST');
      assert.equal(req.headers().origin, origin);
      assert.equal(url.search, '');
      if (['/v1/auth/signup','/v1/auth/signin','/v1/auth/recover','/v1/auth/resend-confirmation'].includes(endpoint)) {
        assert.equal(body.email, email);
        assert.equal(auth, undefined);
      }
      switch (endpoint) {
        case '/v1/auth/signup':
          assert.equal(body.password, initial);
          password = body.password;
          return reply({ok:true, pending_confirmation:true, user:{id:'pending'}, session:null});
        case '/v1/auth/signin':
          if (!confirmed) return fail(400, 'email_not_confirmed', 'أكد بريدك الإلكتروني أولاً.');
          if (body.password !== password) return fail(400, 'invalid_credentials', 'تحقق من بياناتك.');
          return reply(session);
        case '/v1/auth/resend-confirmation':
        case '/v1/auth/recover':
          assert.deepEqual(body, {email});
          if (!retry) {
            retry = true;
            return fail(503, 'AUTH_EMAIL_UNAVAILABLE', 'تعذّر إرسال البريد. حاول لاحقًا.');
          }
          return reply({ok:true, message:'إذا كان الحساب يحتاج هذه الخطوة، تحقّق من بريدك.'});
        case '/v1/auth/refresh':
          assert.deepEqual(body, {refresh_token:confirmed ? 'recovery-proof' : 'signup-proof'});
          confirmed = true;
          return reply(session);
        default:
          assert.equal(auth, 'Bearer verified-access');
          if (endpoint === '/v1/auth/update-password') {
            assert.deepEqual(body, {password:changed});
            password = body.password;
            return reply({ok:true});
          }
          if (endpoint === '/v1/auth/signout') return reply({ok:true});
          if (endpoint === '/v1/auth/bootstrap-project') return reply({ok:true, user, project});
          if (endpoint === '/v1/auth/projects') return reply({ok:true, projects:[project]});
          if (endpoint === '/v1/projects/fixture-project/workspace/plan-source') return reply({ok:true, sources:[]});
          if (endpoint === '/v1/projects/fixture-project/workspace') {
            const data = {state:{head:null, baseline:null, history:[], revision_id:null}, ready_examples:{examples:[]},
              generated_versions:{versions:[]}, brief_read_latest:{read:null}};
            assert.ok(Object.hasOwn(data, body.action), body.action);
            return reply({ok:true, ...data[body.action]});
          }
          assert.fail('Unexpected request ' + endpoint);
      }
    } catch (e) {
      errors.push(e.message);
      return route.abort();
    }
  });

  let page;
  const field = id => page.locator('#' + id);
  const tap = id => press(page, size, '#' + id);
  const fill = (id, value) => field(id).fill(value);
  const callback = async hash => {
    // Mail clients open links in another tab, without the original form state.
    if (page) await page.close();
    page = await context.newPage();
    page.on('pageerror', err => errors.push(err.message));
    await page.goto(origin + '/' + hash);
    assert.equal(new URL(page.url()).hash, '', 'credentials and errors are scrubbed immediately');
  };
  const noSession = async () => {
    assert.equal(await page.evaluate(() => localStorage.getItem('acs_supabase_session_v1')), null);
    assert.equal(await page.evaluate(() => localStorage.getItem('acs_password_recovery_v1')), null);
    assert.equal(await field('designWorkspace').isVisible(), false);
  };
  const submit = async (action, role='status') => {
    const url = api + '/v1/auth/' + action;
    await Promise.all([page.waitForResponse(r => r.url() === url && r.request().method() === 'POST'), tap('lgGo')]);
    await page.locator('#acsAuthForm[aria-busy=false]').waitFor({state:'attached'});
    assert.deepEqual(errors, []);
    assert.equal(await field('acsAuthStatus').getAttribute('role'), role);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
  };
  const leaveWorkspace = async () => {
    await field('cwBriefForm').waitFor({state:'visible'});
    assert.equal(await field('cwProject').inputValue(), project.id);
    await Promise.all([page.waitForNavigation({waitUntil:'domcontentloaded'}), tap('cwLogout')]);
    await field('acsAuthEmailToggle').waitFor({state:'visible'});
    await noSession();
  };
  try {
    await callback('?signin=1');
    await tap('lgSignup');
    await fill('lgEmail', 'invalid-address');
    await fill('lgPassword', initial);
    await tap('lgGo');
    assert.equal(await field('lgEmail').getAttribute('aria-invalid'), 'true');
    assert.deepEqual(calls, []);
    await fill('lgEmail', email);
    await submit('signup');
    await noSession();
    assert.equal(await field('lgPassword').inputValue(), '');
    assert.equal(await field('lgEmail').inputValue(), email);
    assert.equal(await field('acsAuthResend').isVisible(), true, 'no collapsed form after pending signup');
    assert.match(await field('acsAuthStatus').innerText(), /البريد غير الهام/);
    assert.equal(await page.evaluate(() => document.activeElement.id), 'acsAuthStatus');
    assert.equal(await field('acsAuthResend').evaluate(el => !!el.closest('#acsAuthMessages')), true);
    assert.equal(await field('acsAuthResend').evaluate(el => el.getBoundingClientRect().bottom <= innerHeight), true,
      'the resend action is within reach without scrolling after registration');

    await fill('lgPassword', initial);
    await submit('signin', 'alert');
    await noSession();
    await tap('acsAuthResend');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'lgGo');
    assert.equal(await field('lgPassword').isVisible(), false);
    await submit('resend-confirmation', 'alert');
    assert.match(await field('acsAuthStatus').innerText(), /تعذّر/);
    await submit('resend-confirmation');
    assert.equal(await field('login').getAttribute('data-auth-mode'), 'confirm');
    assert.deepEqual(calls, ['signup','signin','resend-confirmation','resend-confirmation'].map(x => '/v1/auth/' + x));

    await callback('#error=access_denied&error_code=otp_expired&error_description=expired');
    await field('acsAuthStatus').waitFor({state:'visible'});
    assert.equal(await field('acsAuthStatus').getAttribute('role'), 'alert');
    await noSession();
    assert.equal(calls.length, 4);
    await callback('#access_token=unverified&type=signup&refresh_token=signup-proof');
    // The account a link opened is named, not only its project (audit 25 Dec 2026).
    await page.locator('#cwStatus', {hasText:email}).waitFor({state:'attached'});
    await leaveWorkspace();

    await tap('acsAuthEmailToggle');
    await fill('lgEmail', email);
    await fill('lgPassword', 'wrong-password');
    await submit('signin', 'alert');
    await noSession();
    await tap('acsAuthRecover');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'lgGo');
    assert.equal(await field('lgPassword').inputValue(), '');
    assert.equal(await field('lgPassword').isVisible(), false);
    const start = calls.length;
    await submit('recover');
    assert.equal(await field('login').getAttribute('data-auth-mode'), 'recover');
    await callback('#access_token=unverified&type=recovery&refresh_token=recovery-proof');
    await field('lgPasswordConfirm').waitFor({state:'visible'});
    await fill('lgPassword', changed);
    await fill('lgPasswordConfirm', initial);
    await tap('lgGo');
    assert.equal(await field('lgPasswordConfirm').getAttribute('aria-invalid'), 'true');
    await fill('lgPasswordConfirm', changed);
    await submit('update-password');
    await noSession();
    assert.deepEqual(calls.slice(start), ['/v1/auth/recover','/v1/auth/refresh','/v1/auth/update-password'],
      'no workspace access or extra update during recovery');
    assert.equal(await field('lgEmail').isVisible(), true);
    assert.equal(await field('lgEmail').inputValue(), email);
    assert.equal(await field('lgPassword').inputValue(), '');
    assert.equal(await field('lgPasswordConfirm').inputValue(), '');
    await fill('lgPassword', initial);
    await submit('signin', 'alert');
    await fill('lgPassword', changed);
    await submit('signin');
    await leaveWorkspace();
    assert.equal(calls.filter(x => x === '/v1/auth/signout').length, 2);
    assert.deepEqual(errors, []);
    assert.deepEqual(backend, [], 'no other remote requests');
    console.log('PASS email lifecycle with simulated delivery:', size.name, origin);
  } finally {
    await context.close();
  }
}

(async () => {
  const browser = await PW.launch();
  try {
    await emailJourney(browser, SIZES[0], alias, 'acs-fixture+mail@outlook.com');
    await emailJourney(browser, SIZES[1], site, 'acs-fixture@example.test');
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
