import assert from 'node:assert/strict';

// First-party journey events (review finding 22): the client module
// (public/app/core/journey.mjs) offline. Each test gives createJourney() its own
// browser stand-ins: the clock, storage, timers, sendBeacon and fetch.
// What is checked: Do Not Track / Global Privacy Control send nothing; the steps
// of the fixed list only, with nothing but their fields; brief_started and
// preview_shown once a load; the 2 s batch, 20 at most a request; the anonymous
// id kept 30 days (one a load when storage is closed); the session token only by
// fetch; and journey() never throws, whatever the browser does.
import {
  createJourney, failureCode, journey, ANON_KEY, ANON_DAYS, BATCH_MS, MAX_BATCH, SAME_PER_LOAD, PER_LOAD,
  JOURNEY_EVENTS, JOURNEY_SURFACES, OURS_KEY, VISIT_MS, watchVisit,
} from '../../public/app/core/journey.mjs';

const URL_ = 'https://api.example.test/v1/events';
const ID_A = '11111111-1111-4111-8111-111111111111';
const ID_B = '22222222-2222-4222-8222-222222222222';
const PROJECT = 'AAAAAAAA-0000-4000-8000-00000000000A';
const DAY = 864e5;

function memoryStorage(seed = {}) {
  const map = new Map(Object.entries(seed));
  return {map, getItem: k => (map.has(k) ? map.get(k) : null), setItem: (k, v) => map.set(k, String(v))};
}

function harness(over = {}) {
  const sent = [], fetched = [], timers = [], hides = [];
  let ids = [ID_A, ID_B], now = 1_800_000_000_000;
  const storage = over.storage === undefined ? memoryStorage() : over.storage;
  const env = {
    navigator: over.navigator || {},
    storage: () => { if (storage === 'closed') throw new Error('SecurityError'); return storage; },
    randomUUID: () => ids.shift(),
    now: () => now,
    endpoint: () => (over.endpoint === undefined ? URL_ : over.endpoint),
    token: () => over.token || null,
    beacon: over.beacon || ((url, body) => { sent.push({url, body: JSON.parse(body)}); return true; }),
    fetch: over.fetch || ((url, init) => { fetched.push({url, init, body: JSON.parse(init.body)}); return Promise.resolve({}); }),
    setTimeout: (fn, ms) => { timers.push({fn, ms}); return timers.length; },
    clearTimeout: id => { if (timers[id - 1]) timers[id - 1].cleared = true; },
    onHide: fn => hides.push(fn),
  };
  const j = createJourney(env);
  return {
    j, sent, fetched, timers, hides, storage,
    tick() { const live = timers.filter(t => !t.cleared && !t.ran); for (const t of live) { t.ran = true; t.fn(); } },
    later(ms) { now += ms; },
  };
}

const settle = () => new Promise(resolve => setImmediate(resolve));

// ── the fixed list ──────────────────────────────────────────────────────────
assert.deepEqual([...JOURNEY_EVENTS], ['visited', 'brief_started', 'preview_shown', 'plan_drawn', 'saved', 'failed']);
assert.deepEqual([...JOURNEY_SURFACES], ['visitor', 'workspace']);
assert.equal(BATCH_MS, 2000);
assert.equal(MAX_BATCH, 20);
assert.equal(ANON_DAYS, 30);
{
  const h = harness();
  assert.equal(h.j.journey('page_view', {surface: 'visitor'}), false, 'an unknown step');
  assert.equal(h.j.journey('brief_started', {surface: 'admin'}), false, 'an unknown surface');
  assert.equal(h.j.journey('brief_started', {}), false, 'no surface');
  assert.equal(h.j.journey('plan_drawn', {surface: 'visitor'}), false, 'plan_drawn needs its kind');
  assert.equal(h.j.journey('plan_drawn', {surface: 'visitor', kind: 'other'}), false);
  assert.equal(h.j.journey('saved', {surface: 'workspace', kind: 'quick'}), false, 'a kind of another step');
  assert.equal(h.j.journey('saved', {surface: 'workspace', kind: 'approve', brief: 'فيلا دورين', name: 'مشروعي', size: 42,
    project: PROJECT}), true);
  assert.equal(h.j.journey('failed', {surface: 'visitor', code: 'تعذّر الحفظ على الجهاز'}), true);
  assert.equal(h.j.journey('failed', {surface: 'visitor', code: 'DRAFT_CHANGED', message: 'تغيّرت المسودة'}), true);
  assert.equal(h.j.journey('brief_started', {surface: 'visitor', kind: 'quick', code: 'X_Y'}), true);
  assert.deepEqual(h.j.pending(), [
    {event: 'saved', surface: 'workspace', kind: 'approve', project: PROJECT.toLowerCase()},
    {event: 'failed', surface: 'visitor', code: 'UNKNOWN'},
    {event: 'failed', surface: 'visitor', code: 'DRAFT_CHANGED'},
    {event: 'brief_started', surface: 'visitor'},
  ], 'nothing but the step, its surface, kind, code and project: never a brief, a name, a size or a message');
  for (const [value, code] of [['ACS_UPSTREAM_BILLING', 'ACS_UPSTREAM_BILLING'], [{code: 'HEAD_CHANGED'}, 'HEAD_CHANGED'],
    ['lowercase', 'UNKNOWN'], ['A', 'UNKNOWN'], [null, 'UNKNOWN'], [{message: 'X'}, 'UNKNOWN'], ['A'.repeat(65), 'UNKNOWN']])
    assert.equal(failureCode(value), code, JSON.stringify(value));
  assert.equal(h.j.journey('saved', {surface: 'visitor', kind: 'save', project: 'not-a-project'}), true);
  assert.deepEqual(h.j.pending().at(-1), {event: 'saved', surface: 'visitor', kind: 'save'}, 'a project that is not an id is left out');
}
console.log('PASS: the five steps of the list only, with their surface, kind, code and project, nothing else');

// ── Do Not Track / Global Privacy Control ───────────────────────────────────
for (const navigator of [{doNotTrack: '1'}, {globalPrivacyControl: true}, {doNotTrack: '1', globalPrivacyControl: true}]) {
  const h = harness({navigator});
  for (const event of JOURNEY_EVENTS)
    assert.equal(h.j.journey(event, {surface: 'visitor', kind: event === 'saved' ? 'save' : 'quick', code: 'X_Y'}), false);
  h.j.flush(); h.tick(); h.hides.forEach(fn => fn());
  assert.deepEqual([h.sent, h.fetched, h.j.pending()], [[], [], []], JSON.stringify(navigator));
  assert.equal(h.storage.map.size, 0, 'not even an id is made');
}
{
  const h = harness({navigator: {doNotTrack: '0', globalPrivacyControl: false}});
  assert.equal(h.j.journey('brief_started', {surface: 'visitor'}), true, 'a browser that sends neither signal');
  const throwing = harness({navigator: {get doNotTrack() { throw new Error('blocked'); }}});
  assert.equal(throwing.j.journey('brief_started', {surface: 'visitor'}), false, 'a signal that cannot be read counts as one');
}
console.log('PASS: Do Not Track or Global Privacy Control: nothing is queued, sent or kept');

// ── FB-03: a browser driven by automation (Playwright, Selenium, QA bots) ────
for (const navigator of [{webdriver: true}, {webdriver: true, doNotTrack: '0', globalPrivacyControl: false}]) {
  const h = harness({navigator});
  for (const surface of ['visitor', 'workspace'])
    for (const event of JOURNEY_EVENTS)
      assert.equal(h.j.journey(event, {surface, kind: event === 'saved' ? 'save' : 'quick', code: 'X_Y'}), false);
  h.j.flush(); h.tick(); h.hides.forEach(fn => fn());
  assert.deepEqual([h.sent, h.fetched, h.j.pending()], [[], [], []], JSON.stringify(navigator));
  assert.equal(h.storage.map.size, 0, 'not even an id is made');
}
{
  const h = harness({navigator: {webdriver: false}});
  assert.equal(h.j.journey('brief_started', {surface: 'visitor'}), true, 'a browser a person drives');
}
console.log('PASS: a browser driven by automation (navigator.webdriver) sends nothing and keeps no id');

// ── the owner's own browser ─────────────────────────────────────────────────
{
  const h = harness({storage: memoryStorage({[OURS_KEY]: '1'})});
  for (const event of ['visited', 'brief_started'])
    assert.equal(h.j.journey(event, {surface: 'visitor'}), false, event);
  h.j.flush(); h.tick();
  assert.deepEqual([h.sent, h.fetched, h.j.pending(), h.storage.map.size], [[], [], [], 1], 'nothing sent, no id made');
  assert.equal(harness({storage: 'closed'}).j.journey('visited', {surface: 'visitor'}), true, 'closed storage names nobody ours');
}
console.log("PASS: a browser that opened the owner's page sends nothing");

// ── a visit: three seconds in view ──────────────────────────────────────────
{
  const visit = (state = 'visible') => {
    const timers = [], listeners = new Set();
    let sends = 0;
    const page = {visibilityState: state, addEventListener: (_, fn) => listeners.add(fn), removeEventListener: (_, fn) => listeners.delete(fn)};
    watchVisit({page, send: () => { sends += 1; },
      setTimeout: (fn, ms) => { timers.push({fn, ms, live: true}); return timers.length; },
      clearTimeout: id => { timers[id - 1].live = false; }});
    return {timers, listeners, sends: () => sends,
      show(next) { page.visibilityState = next; for (const fn of [...listeners]) fn(); },
      run() { for (const t of timers.filter(t => t.live)) { t.live = false; t.fn(); } }};
  };
  const seen = visit();
  assert.deepEqual([seen.timers.length, seen.timers[0].ms, seen.sends()], [1, VISIT_MS, 0], 'not at once');
  seen.run();
  assert.deepEqual([seen.sends(), seen.listeners.size], [1, 0]);
  const behind = visit('hidden');
  assert.equal(behind.timers.length, 0, 'a tab opened behind another');
  behind.show('visible'); behind.show('hidden'); behind.run();
  assert.equal(behind.sends(), 0, 'left before three seconds');
  behind.show('visible'); behind.run();
  assert.equal(behind.sends(), 1, 'then looked at');
  const h = harness();
  assert.equal(h.j.journey('visited', {surface: 'visitor'}), true);
  assert.equal(h.j.journey('visited', {surface: 'visitor'}), false, 'once a load');
  assert.deepEqual(h.j.pending(), [{event: 'visited', surface: 'visitor'}], 'the step and its surface, no address or referrer');
}
console.log('PASS: visited once, after three seconds in view');

// ── once a load ─────────────────────────────────────────────────────────────
{
  const h = harness();
  assert.equal(h.j.journey('brief_started', {surface: 'visitor'}), true);
  assert.equal(h.j.journey('brief_started', {surface: 'visitor'}), false, 'the second character');
  assert.equal(h.j.journey('brief_started', {surface: 'workspace'}), true, 'once per surface');
  assert.equal(h.j.journey('preview_shown', {surface: 'workspace', project: PROJECT}), true);
  assert.equal(h.j.journey('preview_shown', {surface: 'workspace'}), false, 'the next drawing');
  for (let i = 0; i < SAME_PER_LOAD; i++) assert.equal(h.j.journey('failed', {surface: 'visitor', code: 'LOCAL_GENERATION_FAILED'}), true);
  assert.equal(h.j.journey('failed', {surface: 'visitor', code: 'LOCAL_GENERATION_FAILED'}), false, 'the same step at most three times a load');
  assert.equal(h.j.journey('failed', {surface: 'visitor', code: 'DRAFT_CHANGED'}), true, 'another code is another step');
  assert.equal(h.j.pending().length, 3 + SAME_PER_LOAD + 1);
  const many = harness();
  let kept = 0;
  for (let i = 0; i < PER_LOAD + 50; i++) {
    const code = 'CODE_' + i;
    if (many.j.journey('failed', {surface: 'workspace', code})) kept++;
  }
  assert.equal(kept, PER_LOAD, 'and at most this many in all');
}
console.log('PASS: brief_started and preview_shown once a load and surface; repeats are capped');

// ── the batch ───────────────────────────────────────────────────────────────
{
  const h = harness();
  h.j.journey('brief_started', {surface: 'visitor'});
  h.j.journey('plan_drawn', {surface: 'visitor', kind: 'quick'});
  assert.equal(h.sent.length, 0, 'nothing leaves at once');
  assert.equal(h.timers.length, 1, 'one timer for the batch');
  assert.equal(h.timers[0].ms, BATCH_MS);
  h.tick();
  assert.equal(h.sent.length, 1);
  assert.equal(h.sent[0].url, URL_);
  assert.deepEqual(h.sent[0].body, {anon_id: ID_A, events: [
    {event: 'brief_started', surface: 'visitor'}, {event: 'plan_drawn', surface: 'visitor', kind: 'quick'}]});
  assert.deepEqual(Object.keys(h.sent[0].body), ['anon_id', 'events']);
  h.j.journey('saved', {surface: 'visitor', kind: 'save'});
  assert.equal(h.timers.length, 2, 'a new batch, a new timer');
  h.hides[0]();
  assert.equal(h.sent.length, 2, 'a page being hidden sends what waits');
  assert.ok(h.timers[1].cleared, 'and its timer is cleared');
  h.hides[0]();
  assert.equal(h.sent.length, 2, 'nothing more to send');

  const full = harness();
  for (let i = 0; i < MAX_BATCH; i++) full.j.journey('failed', {surface: 'workspace', code: 'CODE_' + i});
  assert.equal(full.sent.length, 1, 'twenty steps leave without waiting');
  assert.equal(full.sent[0].body.events.length, MAX_BATCH);
  assert.ok(full.timers[0].cleared);
  full.j.journey('failed', {surface: 'workspace', code: 'CODE_X'});
  full.tick();
  assert.deepEqual(full.sent.map(s => s.body.events.length), [MAX_BATCH, 1]);
  assert.equal(full.sent[1].body.anon_id, full.sent[0].body.anon_id, 'one id for the load');
}
console.log('PASS: steps wait up to 2 s and leave together, 20 a request at most, and when the page is hidden');

// ── the anonymous id ────────────────────────────────────────────────────────
{
  const h = harness();
  h.j.journey('brief_started', {surface: 'visitor'}); h.tick();
  const kept = JSON.parse(h.storage.map.get(ANON_KEY));
  assert.equal(kept.id, ID_A);
  const again = harness({storage: memoryStorage({[ANON_KEY]: JSON.stringify(kept)})});
  again.later(ANON_DAYS * DAY - 60_000);                           // the next load, a day under 30 later
  assert.equal(again.j.anonId(), ID_A, 'the same browser keeps its id for 30 days');
  const renewed = harness({storage: memoryStorage({[ANON_KEY]: JSON.stringify({id: ID_B, at: 1_800_000_000_000 - ANON_DAYS * DAY})})});
  assert.equal(renewed.j.anonId(), ID_A, 'after 30 days a new id');
  assert.deepEqual(JSON.parse(renewed.storage.map.get(ANON_KEY)), {id: ID_A, at: 1_800_000_000_000});
  for (const bad of ['{not json', JSON.stringify({id: 'x', at: 1}), JSON.stringify({id: ID_B, at: 9e15}), JSON.stringify([ID_B])]) {
    const damaged = harness({storage: memoryStorage({[ANON_KEY]: bad})});
    assert.equal(damaged.j.anonId(), ID_A, 'a damaged or future copy is replaced: ' + bad);
  }
  const closed = harness({storage: 'closed'});
  closed.j.journey('brief_started', {surface: 'visitor'}); closed.tick();
  closed.j.journey('saved', {surface: 'visitor', kind: 'save'}); closed.tick();
  assert.deepEqual(closed.sent.map(s => s.body.anon_id), [ID_A, ID_A], 'storage closed: one id for this load');
  const quota = harness({storage: {getItem: () => null, setItem: () => { throw new Error('QuotaExceededError'); }}});
  assert.equal(quota.j.anonId(), ID_A);
  const env = {randomBytes: n => new Uint8Array(n).fill(171), endpoint: () => URL_, beacon: () => true, setTimeout: () => 1};
  const fallback = createJourney(env).anonId();
  assert.match(fallback, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/, 'random bytes made into a v4 id');
  assert.equal(createJourney({endpoint: () => URL_}).anonId(), null, 'no randomness, no id');
}
console.log('PASS: a random id kept 30 days, renewed after, one a load when storage is closed');

// ── the way out ─────────────────────────────────────────────────────────────
{
  const off = harness({endpoint: ''});
  assert.equal(off.j.journey('brief_started', {surface: 'visitor'}), false, 'no endpoint (not the official origin): nothing queued');
  assert.equal(off.j.pending().length, 0);

  const refused = harness({beacon: () => false});
  refused.j.journey('brief_started', {surface: 'visitor'}); refused.tick();
  assert.equal(refused.fetched.length, 1, 'a refused beacon goes by fetch');
  const init = refused.fetched[0].init;
  assert.equal(init.keepalive, true);
  assert.equal(init.mode, 'no-cors');
  assert.equal(init.credentials, 'omit');
  assert.ok(!('Authorization' in init.headers), 'no token without a session');

  const signed = harness({token: 'session-token'});
  signed.j.journey('preview_shown', {surface: 'workspace', project: PROJECT}); signed.tick();
  assert.equal(signed.sent.length, 0, 'a session token goes by fetch: sendBeacon carries no header');
  assert.equal(signed.fetched[0].init.headers.Authorization, 'Bearer session-token');
  assert.equal(signed.fetched[0].init.mode, 'cors');
  assert.equal(signed.fetched[0].init.keepalive, true);
  assert.deepEqual(signed.fetched[0].body.events, [{event: 'preview_shown', surface: 'workspace', project: PROJECT.toLowerCase()}]);
  assert.ok(!('account_id' in signed.fetched[0].body), 'the account is never in the body: the server reads the token');

  let beaconed = 0;
  const rejected = harness({token: 't', fetch: () => Promise.reject(new TypeError('Failed to fetch')),
    beacon: () => { beaconed++; return true; }});
  rejected.j.journey('brief_started', {surface: 'workspace'}); rejected.tick();
  await settle();
  assert.equal(beaconed, 1, 'a refused fetch with the token goes again without it');
}
console.log('PASS: sendBeacon, fetch with keepalive when it is refused, and the session token only by fetch');

// ── never throws ────────────────────────────────────────────────────────────
{
  const boom = () => { throw new Error('boom'); };
  const unhandled = [];
  process.on('unhandledRejection', e => unhandled.push(e));
  const h = harness({beacon: boom, fetch: boom});
  assert.doesNotThrow(() => { h.j.journey('brief_started', {surface: 'visitor'}); h.tick(); h.j.flush(); });
  const rejecting = harness({beacon: () => false, fetch: () => Promise.reject(new Error('offline'))});
  assert.doesNotThrow(() => { rejecting.j.journey('brief_started', {surface: 'visitor'}); rejecting.tick(); });
  const hostile = createJourney({navigator: {}, storage: boom, randomUUID: boom, now: boom, endpoint: () => URL_,
    beacon: boom, fetch: boom, setTimeout: boom, clearTimeout: boom, onHide: boom, token: boom});
  assert.doesNotThrow(() => {
    for (const event of JOURNEY_EVENTS) hostile.journey(event, {surface: 'visitor', kind: 'save', code: 'X_Y'});
    hostile.journey(null, null); hostile.journey('failed', 'not fields'); hostile.flush();
  });
  const weird = harness();
  assert.doesNotThrow(() => { weird.j.journey('failed', {surface: 'visitor', get code() { throw new Error('getter'); }}); });
  assert.equal(journey('brief_started', {surface: 'visitor'}), false, 'outside a browser the shared journey sends nothing');
  await settle();
  assert.deepEqual(unhandled, [], 'no rejected promise is left unhandled');
}
console.log('PASS: journey() never throws, whatever sendBeacon, fetch, storage or timers do');
