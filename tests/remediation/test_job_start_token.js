'use strict';
// Launch test 2026-12-02: a chat edit started at 03:56:42 with a token signed in
// about an hour earlier. The server runs a workspace job with the member's own
// token, so the token ended mid-job and the job failed. Here, the shipped auth
// controller (engine-guard.js) and the shipped workspace request
// (connected-workspace.mjs fetchApi) with a controlled network: every request
// that starts a job goes with a token that outlives it, the server's own refusal
// is answered by one renewal and one resend, and the page's sign-out still ends
// its own session.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {webcrypto} = require('node:crypto');

const GUARD = fs.readFileSync('public/app/boot/engine-guard.js', 'utf8');
const WORKSPACE = fs.readFileSync('public/app/ui/connected-workspace.mjs', 'utf8');
// Audit UXD-13: the page waits on each call as design-status.mjs says; that helper is
// imported (audit TC-06), not cut out of the page.
let callTimeout, inLine;
const KEY = 'acs_supabase_session_v1';
const PROJECT = '11111111-1111-4111-8111-111111111111';
const now = () => Math.floor(Date.now() / 1000);
// The page's own 15 s wait (a file that hangs) holds no finished test open.
const brief = (act, ms) => { const timer = setTimeout(act, ms); if (ms === 15000) timer.unref(); return timer; };
const session = (minutes, n = 'a') => ({access_token: 'access-' + n, refresh_token: 'refresh-' + n,
  expires_at: now() + Math.round(minutes * 60), user: {id: 'user-a', email: 'a@example.test'}});
const reply = (data, status = 200) => ({ok: status < 400, status, text: async () => JSON.stringify(data)});
const STARTS = {
  generate: {action: 'generate', job_id: 'job-1', confirmed: true, max_provider_calls: 3},
  chat_edit: {action: 'chat_edit', job_id: 'job-1', expected_head: 'plan_head', notes: [{text: 'وسّع المجلس'}], confirmed: true, max_provider_calls: 3},
  read_brief: {action: 'read_brief', job_id: 'job-1', brief: 'فيلا سكنية على أرض 20 × 30 م', confirmed: true, max_provider_calls: 1},
  resume: {action: 'resume', job_id: 'job-1', resume_job_id: 'job-0', confirmed: true, max_provider_calls: 3},
  design: {action: 'design', job_id: 'job-1', brief: 'فيلا سكنية على أرض 20 × 30 م', confirmed: true, expected_head: null},
};

// The page as it ships: engine-guard.js in a controlled window, and the
// workspace's own request function cut from connected-workspace.mjs.
function page(stored, workspace, renewal = null, extra = {}) {
  const map = new Map(stored ? [[KEY, JSON.stringify(stored)]] : []), calls = [], nodes = new Map(), replaced = [];
  let renewals = 0;
  function element(id) {
    if (nodes.has(id)) return nodes.get(id);
    const events = {}, classes = new Set();
    const e = {id, value: '', hidden: false, disabled: false, style: {}, textContent: '', attrs: {}, children: [],
      classList: {toggle(k, v) {if (v) classes.add(k); else classes.delete(k);}, add: k => classes.add(k), remove: k => classes.delete(k), contains: k => classes.has(k)},
      setAttribute(k, v) {this.attrs[k] = v;}, getAttribute(k) {return this.attrs[k];}, addEventListener(k, fn) {events[k] = fn;},
      focus() {}, appendChild(child) {this.children.push(child);}, emit(k) {return events[k] && events[k]({preventDefault() {}});}};
    nodes.set(id, e); return e;
  }
  const header = element('header');
  // No sign-out button exists until addLogout() makes one.
  const document = {readyState: 'loading', getElementById: id => id === 'acsLogout' ? null : element(id), querySelector: s => s === '#left header' ? header : null,
    addEventListener() {}, dispatchEvent() {}, createElement: () => element('new-' + nodes.size), body: {classList: {remove() {}}}};
  const location = {hostname: 'acs.example.test', origin: 'https://acs.example.test', hash: '', pathname: '/', search: '?signin=1',
    reload() {}, assign() {}, replace(url) {replaced.push(url);}};
  const window = {ACS_API: {configured: 'https://api.example.test', officialOrigin: 'https://acs.example.test', url: p => 'https://api.example.test' + p},
    addEventListener() {}};
  const ctx = {document, location, window, console, setTimeout: brief, clearTimeout, AbortController, URL, URLSearchParams, CustomEvent: class {},
    history: {replaceState() {}}, crypto: webcrypto, TextEncoder, btoa: s => Buffer.from(s, 'binary').toString('base64'),
    sessionStorage: {getItem: () => null, setItem() {}, removeItem() {}},
    localStorage: {get length() {return map.size;}, key: i => Array.from(map.keys())[i] ?? null, getItem: k => map.get(k) || null,
      setItem: (k, v) => map.set(k, v), removeItem: k => map.delete(k)},
    fetch: async (url, opts) => {
      const path = new URL(url).pathname, call = {path, token: (opts.headers.authorization || '').slice(7), body: JSON.parse(opts.body || '{}')};
      calls.push(call);
      if (path === '/v1/auth/refresh') {renewals++; return renewal ? renewal() : reply(session(60, 'renewed-' + renewals));}
      if (path === '/v1/auth/signout') return reply({ok: true});
      if (path === '/v1/projects/' + PROJECT + '/workspace') return workspace(call, calls);
      throw new Error('unexpected request ' + path);
    }};
  vm.runInNewContext(GUARD, ctx);
  const start = WORKSPACE.indexOf('const JOB_STARTS='), end = WORKSPACE.indexOf('async function run(', start);
  const cut = start >= 0 ? WORKSPACE.slice(start, end) : WORKSPACE.slice(WORKSPACE.indexOf('async function fetchApi('), WORKSPACE.indexOf('async function run('));
  const workspaceCtx = vm.createContext({window, projectId: PROJECT, Object, Error, Set, Infinity, callTimeout, ...extra});
  vm.runInContext(cut + '\n;globalThis.fetchApi=fetchApi;', workspaceCtx);
  return {auth: window.ACS_AUTH, fetchApi: workspaceCtx.fetchApi, calls, map, header, replaced,
    workspaceCalls: () => calls.filter(c => c.path.endsWith('/workspace')),
    refreshes: () => calls.filter(c => c.path === '/v1/auth/refresh').length};
}
const accepted = call => reply({ok: true, job: {id: call.body.job_id, state: 'RUNNING'}}, 202);
const refused = () => reply({ok: false, error: {code: 'SESSION_REFRESH_REQUIRED', message: 'تنتهي جلسة دخولك قبل أن تكتمل هذه المهمة.'}}, 401);

let passed = 0;
async function test(name, fn) {await fn(); passed++; console.log('PASS ' + name);}
(async () => {
  ({callTimeout, inLine} = await import('../../public/app/ui/design-status.mjs'));
  await test('every request that starts a job renews a token with 20 minutes left, then starts with the renewed one', async () => {
    for (const [action, body] of Object.entries(STARTS)) {
      const p = page(session(20), accepted);
      const out = await p.fetchApi(body);
      assert.equal(out.job.id, 'job-1', action);
      assert.deepEqual(p.calls.map(c => c.path), ['/v1/auth/refresh', '/v1/projects/' + PROJECT + '/workspace'], action + ': renewed before the start');
      assert.equal(p.workspaceCalls()[0].token, 'access-renewed-1', action + ': the job runs with the renewed token');
      assert.deepEqual(p.workspaceCalls()[0].body, body, action + ': the same start is sent');
      assert.equal(JSON.parse(p.map.get(KEY)).access_token, 'access-renewed-1', action + ': the renewed session is kept');
    }
  });
  await test('a start with more than 35 minutes left goes as it is', async () => {
    const p = page(session(50), accepted);
    await p.fetchApi(STARTS.chat_edit);
    assert.equal(p.refreshes(), 0);
    assert.equal(p.workspaceCalls()[0].token, 'access-a');
  });
  await test('reading and following a job never renews early', async () => {
    for (const body of [{action: 'state'}, {action: 'job', job_id: 'job-1'}, {action: 'designer_files', job_id: 'job-1'}]) {
      const p = page(session(20), () => reply({ok: true}));
      await p.fetchApi(body);
      assert.equal(p.refreshes(), 0, body.action);
      assert.equal(p.workspaceCalls()[0].token, 'access-a', body.action);
    }
    // A plan command is never a job start, whatever its action is called.
    const p = page(session(20), () => reply({ok: true, result: {}}));
    await p.fetchApi({action: 'chat_edit'}, true).catch(() => {});
    assert.equal(p.refreshes(), 0);
  });
  await test('the server refusing a start with a short token: one renewal and the same start once more', async () => {
    // The page's clock says 50 minutes; the server's says less (clocks differ).
    const p = page(session(50), (call, calls) => calls.filter(c => c.path.endsWith('/workspace')).length === 1 ? refused() : accepted(call));
    const out = await p.fetchApi(STARTS.chat_edit);
    assert.equal(out.job.id, 'job-1');
    assert.deepEqual(p.calls.map(c => c.path.split('/').pop()), ['workspace', 'refresh', 'workspace']);
    const [first, second] = p.workspaceCalls();
    assert.deepEqual(second.body, first.body, 'the same job id: nothing else starts');
    assert.equal(second.token, 'access-renewed-1');
  });
  await test('a second refusal is shown, never a loop', async () => {
    const p = page(session(50), refused);
    await assert.rejects(p.fetchApi(STARTS.generate), e => e.code === 'SESSION_REFRESH_REQUIRED' && /جلسة دخولك/.test(e.message));
    assert.equal(p.workspaceCalls().length, 2);
    assert.equal(p.refreshes(), 1);
    // Any other refusal of a start is not answered by a renewal.
    const q = page(session(50), () => reply({ok: false, error: {code: 'GENERATION_IN_PROGRESS', message: 'توجد مهمة جارية.'}}, 409));
    await assert.rejects(q.fetchApi(STARTS.chat_edit), e => e.code === 'GENERATION_IN_PROGRESS');
    assert.equal(q.workspaceCalls().length, 1);
    assert.equal(q.refreshes(), 0);
  });
  // FB-02 (the general manager, 2026-12-15): a start refused by the day's AI spending limit
  // with the member's place in line is asked again by itself every 30 seconds while the page
  // is open (ui/spend-wait.mjs), the same start each time, until it starts or the member stops.
  const lineRefusal = n => reply({ok: false, error: {code: 'SPEND_DAILY_CAP_REACHED', message:
    'بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح، فلم يبدأ الطلب. أنت رقم ' + n + ' في الانتظار لهذا النوع من الطلبات.'}}, 409);
  function line() {
    const waits = [], shown = [], buttons = [];
    const doc = {getElementById: id => id === 'cwStatus' ? {after: b => buttons.push(b)} : null,
      createElement: () => ({remove() {this.gone = true;}})};
    const wait = (e, show) => inLine(e, show, {doc, later: (fn, ms) => {waits.push(ms); setTimeout(fn, 0); return 0;}, cancel() {}});
    return {waits, shown, buttons, extra: {inLine: wait, status: text => shown.push(text)}};
  }
  await test('in line: the same start is asked again every 30 seconds until it starts', async () => {
    for (const [action, body] of Object.entries(STARTS)) {
      const l = line();
      const p = page(session(50), (call, calls) => calls.filter(c => c.path.endsWith('/workspace')).length <= 2
        ? lineRefusal(3 - calls.filter(c => c.path.endsWith('/workspace')).length) : accepted(call), null, l.extra);
      const out = await p.fetchApi(body);
      assert.equal(out.job.id, 'job-1', action);
      assert.equal(p.workspaceCalls().length, 3, action + ': two refusals, then the start');
      for (const call of p.workspaceCalls()) assert.deepEqual(call.body, body, action + ': the same start, the same job id');
      assert.deepEqual(l.waits, [30000, 30000], action);
      assert.match(l.shown[0], /أنت رقم 2 في الانتظار/, action);
      assert.match(l.shown[1], /أنت رقم 1 في الانتظار/, action);
      assert.ok(l.buttons.length === 2 && l.buttons.every(b => b.gone), action + ': «أوقف الانتظار» while waiting only');
    }
  });
  await test('in line: stopping sends nothing more; a refusal without a place, or a read, never waits', async () => {
    const l = line();
    const p = page(session(50), () => lineRefusal(5), null, {...l.extra, inLine: (e, show) => {
      const waiting = l.extra.inLine(e, show); l.buttons[l.buttons.length - 1].onclick(); return waiting;}});
    await assert.rejects(p.fetchApi(STARTS.generate), e => e.code === 'SPEND_DAILY_CAP_REACHED' && /أوقفت الانتظار/.test(e.message));
    assert.equal(p.workspaceCalls().length, 1, 'nothing is sent after the member stops');
    const m = line();
    const q = page(session(50), () => reply({ok: false, error: {code: 'SPEND_DAILY_CAP_REACHED', message: 'بلغ إنفاق اليوم حدّه المسموح، فلم يبدأ الطلب.'}}, 409), null, m.extra);
    await assert.rejects(q.fetchApi(STARTS.chat_edit), e => e.code === 'SPEND_DAILY_CAP_REACHED');
    assert.deepEqual([q.workspaceCalls().length, m.waits], [1, []]);
    const r = page(session(50), () => lineRefusal(1), null, m.extra);
    await assert.rejects(r.fetchApi({action: 'state'}), e => e.code === 'SPEND_DAILY_CAP_REACHED');
    assert.deepEqual([r.workspaceCalls().length, m.waits], [1, []], 'only a start waits in line');
  });
  await test('a session that can no longer be renewed starts nothing and asks to sign in', async () => {
    // The refresh token was revoked (before this change, any device's sign-out did it).
    const p = page(session(20), accepted, () => reply({error: {code: 'refresh_token_not_found', message: 'revoked'}}, 400));
    await assert.rejects(p.fetchApi(STARTS.chat_edit), e => e.code === 'AUTH_REQUIRED' && e.status === 401);
    assert.equal(p.workspaceCalls().length, 0, 'no job starts with a token that would end mid-job');
    assert.equal(p.map.has(KEY), false);
  });
  await test('sign-out on this page still ends its own session at once', async () => {
    const p = page(session(50), accepted);
    // Audit UXAD-10/PDPL-07: this account's drafts and job numbers on this device go too;
    // another account's and the visitor's stay.
    const uid = JSON.parse(p.map.get(KEY)).user.id, mine = 'acs_local_project:' + uid + ':' + PROJECT;
    for (const k of ['acs_brief_draft:' + mine, 'acs_brief_draft:' + mine + ':plot', 'acs_plan_job:' + mine, 'acs_brief_read_job:' + mine, 'acs_plan_source:' + mine])
      p.map.set(k, 'x');
    p.map.set('acs_brief_draft:acs_local_project:someone-else:' + PROJECT, 'y');
    p.map.set('acs_guest_project_v2', 'visitor');
    p.auth.addLogout();
    const button = p.header.children[0];
    assert.equal(button.textContent, 'خروج');
    await button.emit('click');
    assert.equal(p.map.has(KEY), false, 'the stored session is removed');
    assert.equal(await p.auth.freshSession(), null, 'and nothing on the page can use it');
    const out = p.calls.find(c => c.path === '/v1/auth/signout');
    assert.ok(out, 'the server is asked to end it');
    assert.equal(out.token, 'access-a', 'with this device\'s own token');
    assert.deepEqual(p.replaced, ['/?signin=1&signed_out=1']);
    assert.deepEqual(Array.from(p.map.keys()).filter(k => k.includes(mine)), [], 'none of this account\'s keys is left');
    assert.equal(p.map.get('acs_brief_draft:acs_local_project:someone-else:' + PROJECT), 'y', 'another account\'s draft stays');
    assert.equal(p.map.get('acs_guest_project_v2'), 'visitor', 'and the visitor\'s project');
  });
  console.log('JOB START TOKEN: ' + passed + ' passed, 0 failed');
})().catch(e => {console.error(e); process.exitCode = 1;});
