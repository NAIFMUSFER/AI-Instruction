'use strict';
// The browser sees the built HTTPS origins. Their traffic is intercepted, never continued.
// The only network transports here use a literal loopback host, without redirects or proxies.
const http = require('node:http');
const {execFileSync} = require('node:child_process');
const {randomUUID, randomBytes} = require('node:crypto');
const PW = require('../../tools/pw_chromium.js');
const {guestContext} = require('../../tests/remediation/lib_guest_browser.cjs');

const site = 'https://acscube.com';
const api = 'https://acs-engine.onrender.com';
const acs = 18765;
let phase = 'staging guard', failure = '';
function check(value) { if (!value) throw new Error('check failed'); }

function local(port, method, path, headers, body) {
  check((port === acs || port === 54321) && path.startsWith('/'));
  return new Promise((resolve, reject) => {
    const req = http.request({hostname:'127.0.0.1', port, method, path, headers, agent:false}, res => {
      const chunks = [];
      res.on('data', b => chunks.push(b));
      res.on('error', reject);
      res.on('end', () => resolve({status:res.statusCode, headers:res.headers, body:Buffer.concat(chunks)}));
    });
    req.on('error', reject);
    req.setTimeout(20000, () => req.destroy(new Error('local timeout')));
    req.end(body);
  });
}

async function test() {
  check(process.env.GITHUB_ACTIONS === 'true' && process.env.GITHUB_EVENT_NAME === 'push' &&
    process.env.GITHUB_REF === 'refs/heads/acs-staging-20261228' && /^[a-f0-9]{40}$/.test(process.env.GITHUB_SHA));
  phase = 'local account';
  const key = execFileSync('python3', ['tools/stage/supabase_check.py', '--anon'],
    {stdio:['ignore','pipe','ignore'], encoding:'utf8', timeout:30000}).trim();
  const email = 'acs-' + randomUUID() + '@example.com';
  const password = randomBytes(30).toString('hex') + 'xZ5!';
  const signup = await local(54321, 'POST', '/auth/v1/signup',
    {apikey:key, 'content-type':'application/json'}, JSON.stringify({email, password}));
  check([200,201].includes(signup.status));
  const actor = JSON.parse(signup.body);
  check(actor.user.id && actor.access_token);
  phase = 'local project';
  const name = 'مشروع اختبار ' + randomUUID().slice(0,8);
  const create = await local(acs, 'POST', '/v1/auth/projects', {
    origin:site, 'content-type':'application/json', authorization:'Bearer ' + actor.access_token
  }, JSON.stringify({action:'create', name}));
  check(create.status === 200);
  const project = JSON.parse(create.body).projects[0];
  check(project.owner_id === actor.user.id && project.name === name && project.id);
  const workspace = '/v1/projects/' + project.id + '/workspace';
  const rules = new Map([
    ['/health', 'health'], ['/v1/auth/signin', 'signin'], ['/v1/auth/bootstrap-project', 'bootstrap'],
    ['/v1/auth/projects', 'projects'], ['/v1/auth/signout', 'signout'],
    [workspace,'workspace'], [workspace + '/plan-source','uploads']
  ]);
  const seen = new Set();
  phase = 'Chromium';
  const browser = await PW.launch({args:['--disable-background-networking', '--host-resolver-rules=MAP * ~NOTFOUND']});
  try {
    const {context, backend} = await guestContext(browser, {viewport:{width:1440,height:900}}, site,
      {locale:'ar-SA', serviceWorkers:'block'});
    context.setDefaultTimeout(30000);
    await context.routeWebSocket('**/*', socket => { failure ||= 'WebSocket'; return socket.close(); });
    await context.route(api + '/**', async route => {
      const req = route.request(), url = new URL(req.url()), op = rules.get(url.pathname);
      try {
        check(op && !url.search && url.origin === api && req.headers().origin === site);
        const method = req.method();
        check(method === 'OPTIONS' || method === (op === 'health' ? 'GET' : 'POST'));
        if (method === 'POST') {
          const body = req.postDataJSON();
          if (op === 'signin') check(body.email === email && body.password === password);
          if (op === 'projects' || op === 'uploads') check(body.action === 'list');
          if (op === 'workspace') check(['state','ready_examples','generated_versions','brief_read_latest'].includes(body.action));
        }
        const headers = {};
        for (const k of ['origin','authorization','content-type','access-control-request-method','access-control-request-headers']) {
          if (req.headers()[k]) headers[k] = req.headers()[k];
        }
        const res = await local(acs, method, url.pathname, headers, req.postDataBuffer());
        if (res.status !== 200 && res.status !== 204) failure ||= op + ' HTTP ' + res.status;
        check(!failure && res.headers['access-control-allow-origin'] === site);
        if (method !== 'OPTIONS') {
          const data = JSON.parse(res.body);
          if (op === 'signin') check(data.user.id === actor.user.id);
          if (op === 'bootstrap') check(data.project.id === project.id);
          if (op === 'projects') check(data.projects.length === 1 && data.projects[0].id === project.id);
          if (op === 'workspace' && req.postDataJSON().action === 'state') seen.add('state');
          seen.add(op);
        }
        const responseHeaders = Object.fromEntries(Object.entries(res.headers)
          .filter(([k]) => k === 'content-type' || k.startsWith('access-control-')));
        await route.fulfill({status:res.status, headers:responseHeaders, body:res.body});
      } catch {
        failure ||= op || 'unexpected backend route';
        await route.abort().catch(() => {});
      }
    });
    const page = await context.newPage();
    page.on('pageerror', () => { failure ||= 'client exception'; });
    phase = 'built sign-in page';
    await page.goto(site + '/?signin=1');
    check(await page.evaluate(sha => window.ACS_BUILD_INFO?.git_sha === sha, process.env.GITHUB_SHA));
    await page.locator('#acsAuthEmailToggle').click();
    await page.locator('#lgEmail').fill(email);
    await page.locator('#lgPassword').fill(password);
    phase = 'sign-in and project list';
    await page.locator('#lgGo').click();
    await page.locator('#cwProject option').first().waitFor({state:'attached'});
    await page.locator('#cwBriefForm').waitFor({state:'visible'});
    check(await page.locator('#cwProject').inputValue() === project.id);
    check(await page.locator('#cwProject option').count() === 1);
    check(await page.locator('#cwProject option').getAttribute('data-name') === name);
    phase = 'sign-out';
    await page.locator('#cwLogout').click();
    await page.locator('#acsAuthEmailToggle').waitFor({state:'visible'});
    check(await page.evaluate(() => !localStorage.getItem('acs_supabase_session_v1')));
    check(!failure && backend.length === 0);
    check(['signin','bootstrap','state','projects','signout'].every(op => seen.has(op)));
    await context.close();
    console.log('Built UI: local email sign-in, workspace, owned project and sign-out passed.');
  } finally {
    await browser.close();
  }
}
// Credentials, cookies, page text, account IDs and raw exception messages stay off the CI log.
test().catch(() => {
  console.error('Isolated browser check failed at ' + (failure || phase));
  process.exitCode = 1;
});
