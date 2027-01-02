'use strict';
// Run the shipped guest entry with a delayed storage result, preserving the
// real order of its button handlers and recovery continuation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const guestReview = require('../lib/guest_review.js');
const { stripModuleSyntax } = require('../lib/app_source.js');
// Run the imported review inside the same simulated DOM as the guest page.
const source = ['brief-decisions.mjs','guest-workspace.js'].map(file =>
  stripModuleSyntax(fs.readFileSync('public/app/ui/'+file,'utf8'),file)).join('\n');

const IPHONE = { userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1', platform: 'iPhone', maxTouchPoints: 5, ar: true };
const ANDROID = { userAgent: 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36', platform: 'Linux armv8l', maxTouchPoints: 5, ar: false };

async function guest(recovery, interact, scope = 'acs_guest_project_v2', device = IPHONE) {
  const nodes = new Map(), events = new Map();
  let boot, release;
  function element(id) {
    if (nodes.has(id)) return nodes.get(id);
    const listeners = {};
    const node = {
      value: '', append() {}, replaceChildren() {}, dataset: {}, classList: { add() {}, remove() {} },
      // Safari on an iPhone or iPad says it opens rel="ar" links (Apple's AR Quick Look).
      relList: { supports: rel => device.ar && rel === 'ar' },
      setAttribute() {}, removeAttribute() {}, remove() { nodes.delete(id); }, closest() { return null; }, before() {}, after() {}, focus() {},
      addEventListener(name, fn) { listeners[name] = fn; },
      dispatch(name, event) { listeners[name]?.(event); },
      click() { this.dispatch('click'); },
    };
    nodes.set(id, node);
    return node;
  }
  const document = {
    readyState: 'loading',
    documentElement: { classList: { contains: () => false } },   // not the first page
    createTreeWalker: () => ({ nextNode: () => null }), // No text nodes in this DOM.
    body: { classList: { add() {} }, append(banner) { nodes.set(banner.id, banner); }, prepend(banner) { nodes.set(banner.id, banner); } },
    // Each created element is its own node (the guest card and building fields are created too).
    createElement: () => element('created-' + nodes.size),
    getElementById: id => id === 'acsGuestBanner' ? nodes.get(id) : element(id),
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener(name, fn) { if (name === 'DOMContentLoaded') boot = fn; },
    removeEventListener() {},
  };
  let model = null;
  const ACS = {
    guest: true,
    exportModel: () => model,
    showExample() { this.setModel(this.sampleCopy('apartment')); },
    // The first sample a visitor sees is the villa on its plot (owner IMG_1070).
    showVillaExample() { this.setModel(this.sampleCopy('villa')); },
    sampleCopy(kind) {
      return kind === 'villa'
        ? { meta: { acs_sample: { kind: 'villa', source: 'synthetic_sample', storeys_drawn: 1 } }, site: { w: 25, d: 36, boundary_wall: true, features: [{ kind: 'pool' }, { kind: 'parking', stalls: 2 }] } }
        : { meta: { acs_apartment: { source: 'synthetic_sample' } }, site: { w: 20, d: 25 } };
    },
    setModel(value) { model = value; this.guestWorkspace?.modelChanged(); },
    restoreProject(project) { this.setModel(project.model); },   // ui/workspace-ui-wiring.js
    persistence: { recover: () => new Promise(resolve => { release = resolve; }) },
  };
  // The page imports the building word list (audit G-02); the module syntax is stripped here, so it is given.
  const { OTHER_BUILDING } = await import('../../public/app/generated/building-words.mjs');
  // And its reading of a type closed during the trial (FB-01), which a failed generation asks first.
  const { closedRequest, closedMessage } = await import('../../public/app/core/building-type.mjs');
  const { carryGuestBrief, returnGuestBrief } = await import('../../public/app/ui/guest-brief-transfer.mjs');
  const { decide, reviewBrief, splitDecisions } = await import('../../public/app/core/brief-decisions.mjs');
  // What a refused change is answered with (review 2026-12-29); the buttons themselves are the browser suites'.
  const ways = { ...await import('../../public/app/core/written-change.mjs'), ...await import('../../public/app/ui/guest-confirm-card.mjs') };
  vm.runInNewContext(source, { document, CHANGE_SCOPE: '', ...ways, ...await guestReview(document), showSteps() {}, installBackStep() {}, installConfirmCard: () => ({ hide() {}, edit() {}, confirm() {}, ask() {}, askConflict() {}, open: false }), carryGuestBrief, returnGuestBrief, decide, reviewBrief, splitDecisions, window: { history: {state:null}, addEventListener: (name, callback) => events.set(name, callback), ACS, ACS_AUTH: { storageScope: () => scope } }, navigator: device, innerWidth: 1440, setTimeout, clearTimeout, journey: () => false, OTHER_BUILDING, closedRequest, closedMessage, CHANGES_HERE: '' });
  const ready = boot();
  if (interact) ACS.guestWorkspace.sample('warehouse');
  release(recovery);
  await ready;
  return { ACS, element, emit: (name, detail) => events.get(name)?.({ detail }) };
}

// A committed selection must match the sample that the guest labels as ready.
function verifyWarehouseSelection() {
  const moduleText = fs.readFileSync('public/app/ui/workspace-ui-wiring.js', 'utf8');
  const wiring = require('../lib/app_source.js').stripModuleSyntax(moduleText, 'wiring');
  const statements = require('../lib/js_segment.js').topLevelStatements(wiring);
  const start = "document.getElementById('loadWarehouse').onclick=";
  const handler = statements.map(s => wiring.slice(s.start, s.end)).find(s => s.trimStart().startsWith(start));
  assert.ok(handler, 'shipped warehouse button handler exists');
  const button = {}, tasks = [], residential = { type: 'residential' };
  let visible = residential;
  const context = {
    document: { getElementById: () => button }, statusEl: {},
    setTimeout: fn => tasks.push(fn), warehouseModel: () => ({ type: 'warehouse' }),
    localGeneratedModel: model => model, setModel: model => { visible = model; },
  };
  vm.runInNewContext(handler, context);
  button.onclick();
  assert.equal(visible.type, 'warehouse', 'presentation and the ready label must select the new warehouse before returning');
  visible = residential; // A subsequent sample/import is authoritative.
  tasks.forEach(fn => fn());
  assert.equal(visible, residential, 'an older deferred selection must not replace a newer one');
}

(async () => {
  verifyWarehouseSelection();
  for (const interact of [true, false]) {
    const { ACS, element } = await guest({ ok: false, code: 'STORAGE_UNAVAILABLE' }, interact);
    assert.equal(ACS.guestAutosaveReady, false, 'a failed read keeps writes disabled even after an interaction');
    ACS.guestWorkspace.sample('residential');
    element('genText').click();
    assert.equal(ACS.guestAutosaveReady, false, 'a subsequent edit cannot rearm autosave');
  }
  // A recovered west-core draft and the sample use different edit flows.
  // Switching between them must not re-enable writes after a failed read.
  {
    const { ACS, element } = await guest({ ok: false, code: 'STORAGE_UNAVAILABLE' }, false);
    const { apartmentFromBrief } = await import('../../public/app/core/local-apartment.mjs');
    const draft = apartmentFromBrief(fs.readFileSync('tests/fixtures/briefs/west-core-apartment-ar.txt', 'utf8'));
    assert.equal(draft.meta.acs_apartment.variant, 'west_core');
    ACS.setModel(draft);
    assert.equal(element('guestReviseExisting').textContent, 'تعديل الوصف');
    assert.equal(ACS.guestAutosaveReady, false);
    ACS.guestWorkspace.sample('residential');
    assert.equal(element('guestReviseExisting').textContent, 'تعديل التصميم الحالي');
    assert.equal(ACS.guestAutosaveReady, false);
  }
  // A click or rejected build must not relabel the existing sample as generated.
  const studio = await guest({ ok: false, code: 'NO_RECORDS' }, false, 'acs_guest_apartment_20x25_v2');
  assert.equal(studio.element('guestSignin').href, '/?signin=1&example=apartment-20x25');
  assert.equal(studio.element('guestSigninTop').href, studio.element('guestSignin').href, 'same apartment after either sign-in link');
  assert.equal(studio.element('guestStorageNote').hidden, false);
  // Native Quick Look always serves a fixed file. A copied marker or retained link
  // cannot authorize a changed room/width, even between opening the menu and tapping.
  const options = studio.element('guestOptions'), preview = studio.element('guestNativeSample');
  options.open = true; options.dispatch('toggle');
  assert.equal(preview.hidden, false);
  let prevented = false;
  preview.dispatch('click', { preventDefault: () => { prevented = true; } });
  assert.equal(prevented, false);
  studio.ACS.exportModel().site.w = 22;
  preview.dispatch('click', { preventDefault: () => { prevented = true; } });
  assert.equal(prevented, true);
  assert.equal(preview.hidden, true);
  options.dispatch('toggle'); assert.equal(preview.hidden, true);
  studio.ACS.guestWorkspace.sample('residential'); options.dispatch('toggle'); assert.equal(preview.hidden, false);
  const altered = structuredClone(studio.ACS.exportModel());
  altered.site.d = 28;
  studio.ACS.setModel(altered); options.dispatch('toggle'); assert.equal(preview.hidden, true);
  // The page opens on the villa now; the native preview is still the apartment's, offered
  // when the apartment sample is shown, untouched, and never over the villa.
  {
    const first = await guest({ ok: false, code: 'NO_RECORDS' }, false);
    const menu = first.element('guestOptions'), link = first.element('guestNativeSample');
    assert.equal(first.ACS.exportModel().meta.acs_sample.kind, 'villa');
    menu.open = true; menu.dispatch('toggle');
    assert.equal(link.hidden, true, 'no apartment preview over the villa');
    first.ACS.guestWorkspace.sample('residential'); menu.dispatch('toggle');
    assert.equal(link.hidden, false, 'the apartment sample offers its native preview');
    first.ACS.exportModel().site.w = 22; menu.dispatch('toggle');
    assert.equal(link.hidden, true, 'a changed apartment is not the preview');
  }
  // Review 2026-12-08 (FM-16): Quick Look is Apple's. On Android (or a computer) the link
  // would download a .usdz nothing there opens, so the untouched example does not show it.
  {
    const android = await guest({ ok: false, code: 'NO_RECORDS' }, false, 'acs_guest_apartment_20x25_v2', ANDROID);
    const menu = android.element('guestOptions'), link = android.element('guestNativeSample');
    menu.open = true; menu.dispatch('toggle');
    assert.equal(link.hidden, true, 'no iPhone-only link on Android');
  }
  studio.ACS.guestWorkspace.sample('residential');
  studio.element('genText').click();
  studio.emit('acs:local-generation', { ok: false, message: 'لم يكتمل الوصف' });
  assert.equal(studio.element('acsGuestStatus').textContent, 'عمارة تجريبية');
  assert.equal(studio.element('guestFeedback').textContent, 'لم يكتمل الوصف');
  studio.emit('acs:local-generation', { ok: true });
  assert.equal(studio.element('acsGuestStatus').textContent, 'مسودتك المجانية');
  assert.equal(studio.element('guestFeedback').textContent, '');
  for (const result of [{ ok: false, code: 'NO_RECORDS' }, { ok: true, project: { model: { site: {} } } }]) {
    const { ACS } = await guest(result, true);
    assert.equal(ACS.guestAutosaveReady, true, 'successful storage resolution admits local saves');
  }
  console.log('PASS guest recovery gates writes after failed reads, before and after editing');
})().catch(error => { console.error(error); process.exitCode = 1; });
