import {carryGuestBrief, returnGuestBrief} from './guest-brief-transfer.mjs';
import { installDecisions } from './brief-decisions.mjs';
/* Public, local-only workspace. No auth identity, provider call or cloud upload.
   The design stays on this device; only the anonymous journey steps leave
   (core/journey.mjs, review finding 22), and none under Do Not Track / GPC. */
import { openGuestFloorPlan } from './guest-floor-plan.mjs';
import { journey } from '../core/journey.mjs';
import { DESIGNER_STEP, changeSteps, copySteps, showSteps, stillThere, undoneIn } from './guest-confirm-card.mjs';
import { CHANGE_SCOPE, changeOf, leftUndone, statesProgram } from '../core/written-change.mjs';
import { installGuestRoomCard } from './guest-room-card.mjs';
import { installGuestTour } from './guest-tour.mjs';
import { openGuestProjectsDialog, listGuestProjects, projectDetail } from './guest-projects.mjs';
import { installBackStep } from './back-step.mjs';
import { installConfirmCard, westCore, showDraftReview, editDraftBrief } from './guest-confirm-card.mjs';
import { CHANGES_HERE } from '../trust/saved-design.mjs';
// A house, or a building of another use the device does not draw: the server's own word
// list (acs_programs.json building_words), whole words, written by tools/build_building_words.py.
import { OTHER_BUILDING } from '../generated/building-words.mjs';
// A type closed during the trial (clinics and hospitals, readiness FB-01): said, never invited.
import { closedRequest, closedMessage } from '../core/building-type.mjs';

const A = window.ACS;
const $ = id => document.getElementById(id);

async function openGuestWorkspace() {
  if (!A?.guest || $('acsGuestBanner')) return;
  A.finishGuestBoot?.();
  document.body.classList.add('acs-guest');
  // Owner 2026-12-02: a signed-in customer's own approved version, opened from his
  // project («أدوات المجسّم»). The same studio and tools as the visitor's, read-only:
  // nothing is saved on this device, nothing is sent, and the way back is in the bar.
  const member = A.memberStudio || null;
  if (member) document.body.classList.add('acs-member-studio');
  const banner = document.createElement('aside');
  banner.id = 'acsGuestBanner';
  banner.setAttribute('aria-label', 'شريط المشروع');
  // One primary action («مشروع جديد»), two views and one «•••» menu. The ways to
  // begin and the projects on this device live in the start sheet below.
  banner.innerHTML = `
    <div class="guest-identity">
      <strong id="acsGuestStatus" role="status">مشروع تجريبي</strong>
      <span id="guestSaveStatus" role="status">غير محفوظ على هذا الجهاز</span>
    </div>
    <div class="guest-controls">
      <button id="guestStart" type="button" aria-haspopup="dialog">مشروع جديد</button>
      <button id="guestPlan" type="button" aria-haspopup="dialog">المخطط</button>
      <button id="guestViewToggle" type="button">كشف الدور</button>
      <a id="guestSigninTop" class="guest-signin-top" href="/?signin=1">دخول</a>
      <details id="guestOptions">
        <summary id="guestTools" aria-label="المزيد"><span aria-hidden="true">•••</span></summary>
        <div class="guest-menu">
          <p id="guestFacts" hidden></p>
          <p id="guestStorageNote" hidden>تُحفظ تغييرات هذا المثال في مسودة مستقلة على جهازك.</p>
          <button id="guestRevise" type="button" aria-haspopup="dialog" hidden>تعديل التصميم</button>
          <button id="guestReviseExisting" type="button" aria-haspopup="dialog" hidden>تعديل التصميم الحالي</button>
          <button id="guestProjects" type="button" aria-haspopup="dialog">مشاريعي على هذا الجهاز</button>
          <div class="guest-menu-grid" role="group" aria-label="مشاهد المبنى">
            <button id="guestInterior" type="button">من الداخل</button>
            <button id="guestDetail" type="button">تفاصيل المدخل</button>
            <button id="guestStaging" type="button" aria-pressed="true" aria-describedby="guestStagingNote" hidden>إخفاء الأثاث</button>
          </div>
          <p id="guestStagingNote" hidden>الأثاث والتشطيبات المعروضة للتوضيح فقط: ليست من التصميم ولا تدخل في ملفاته.</p>
          <button id="guestNight" type="button" aria-pressed="false" hidden>المنظر ليلاً</button>
          <button id="guestFloors" type="button">الأدوار والطبقات</button>
          <a id="guestNativeSample" class="guest-native-sample" rel="ar" href="/guest-plans/apartment-20x25.usdz" aria-label="فتح مجسّم المثال على الآيفون" hidden><img src="/guest-plans/apartment-20x25-thumb.jpg" width="62" height="44" loading="lazy" decoding="async" alt=""></a>
          <button id="guestExport" type="button">تنزيل ملف المشروع</button>
          <a id="guestSignin" href="/?signin=1">تسجيل الدخول</a>
        </div>
      </details>
    </div>
    <div class="guest-warning" id="guestWarning" hidden>
      <span id="guestFeedback" role="status"></span>
      <div id="guestNext" class="guest-steps" hidden></div>
    </div>
    <div class="guest-changed" id="guestDraftChanged" hidden>
      <a id="guestOpenNewer" href="">افتح التصميم الأحدث</a>
      <button id="guestKeepHere" type="button">احتفظ بما هنا مشروعًا مستقلًا</button>
    </div>
    <button id="guestDownload" type="button" hidden>تنزيل ملف المشروع</button>
    <dialog id="guestStartDialog" class="guest-sheet" dir="rtl" aria-labelledby="guestStartTitle">
      <div class="guest-sheet-head"><h2 id="guestStartTitle">مشروع جديد</h2><button id="guestStartClose" class="guest-sheet-close" type="button" aria-label="إغلاق">✕</button></div>
      <p class="guest-sheet-lead">كيف تحب أن تبدأ؟</p>
      <div class="guest-ways">
        <button id="guestCreate" class="guest-way guest-way-main" type="button"><b>اكتب وصف مبناك</b><span>عمارة سكنية أو مستودع بكلماتك، ونرسم المخطط والمجسّم على جهازك.</span></button>
        <a id="guestNewDraft" class="guest-way guest-way-main" href="/?guest=1&amp;new=1" hidden><b>اكتب وصف مبناك</b><span>مشروع جديد منفصل على هذا الجهاز.</span></a>
        <a id="guestDesignHome" class="guest-way" href="/?signin=1"><b>صمّم بيتك أو فيلتك</b><span>يقرأ المصمم بالذكاء الاصطناعي وصفك ويرسم المخططات والمجسّم · يحتاج تسجيلًا مجانيًا.</span></a>
        <a id="guestUploadPlan" class="guest-way" href="/?signin=1"><b>ارفع مخطط بيتك</b><span>صورة أو PDF أو ملف أوتوكاد DXF · يحتاج تسجيل الدخول.</span></a>
        <div class="guest-way guest-way-examples" role="group" aria-labelledby="guestExamplesTitle">
          <b id="guestExamplesTitle">ابدأ من مثال</b>
          <div class="guest-way-row"><button id="guestVilla" type="button">فيلا بمسبح</button><button id="guestExample" type="button">عمارة سكنية</button><button id="guestWarehouse" type="button">مستودع</button><a id="guestExampleLink" href="/?guest=1&amp;example=apartment-20x25" hidden>افتح المثال</a></div>
        </div>
      </div>
      <section id="guestRecent" class="guest-recent" aria-labelledby="guestRecentTitle" hidden>
        <h3 id="guestRecentTitle">مشاريعك على هذا الجهاز</h3>
        <ul id="guestRecentList"></ul>
        <button id="guestRecentAll" type="button" aria-haspopup="dialog">كل المشاريع ونقلها لجهاز آخر</button>
      </section>
    </dialog>
    <dialog id="guestRevisionDialog" dir="rtl" aria-labelledby="guestRevisionTitle">
      <form id="guestRevisionForm" novalidate>
        <h2 id="guestRevisionTitle">تعديل التصميم</h2>
        <p id="guestRevisionFacts"></p>
        <p id="guestRevisionScope">${CHANGE_SCOPE}</p>
        <label for="guestRevisionText">ماذا تريد أن تغيّر في العمارة؟</label>
        <textarea id="guestRevisionText" rows="3" required aria-describedby="guestRevisionScope" placeholder="مثلاً: خلّ المدخل من الجنوب"></textarea>
        <p id="guestRevisionError" role="alert" hidden></p>
        <div id="guestRevisionNext" class="guest-steps" hidden></div>
        <div><button id="guestApplyRevision" type="submit">تطبيق التعديل</button>
        <button id="guestCancelRevision" type="button">الاحتفاظ بالتصميم الحالي</button></div>
      </form>
    </dialog>`;
  // Final a11y audit FX-06: appended last, the bar seen first was reached after 36 to 41
  // Tab presses. It is fixed in place, so where it sits in the page sets only the order:
  // right after the skip links (the welcome card, when shown, goes before it: index.html
  // writes it there, FM-5).
  const skipLinks = document.querySelectorAll('body > a.acs-skip');
  const before = $('guestIntro')?.parentElement === document.body ? $('guestIntro') : skipLinks[skipLinks.length - 1];
  if (before) before.after(banner);
  else document.body.prepend(banner);
  // The view tools stand under the bar, however many lines it says (a refusal takes three or four).
  if (window.ResizeObserver) new ResizeObserver(() => document.body.style.setProperty('--guest-under', Math.ceil(banner.getBoundingClientRect().bottom + 8) + 'px')).observe(banner);
  // The member is signed in: the visitor's landing is not for him.
  if (member) { $('guestIntro')?.remove(); document.documentElement.classList.remove('acs-landing'); }
  else showIntro();
  fitBar(banner);
  // Mesh selection opens the canonical inspector on top of the guest scene.
  // Its close API preserves selection so the visitor can return to the model.
  const inspectorToolbar = document.querySelector('#acsWorkspace .ws-top');
  if (inspectorToolbar) {
    const back = document.createElement('button');
    back.id = 'guestReturnToModel';
    back.type = 'button';
    back.className = 'ws-btn';
    back.textContent = 'العودة إلى المجسّم';
    back.addEventListener('click', () => {
      A.workspace.close();
      $('guestTools').focus();
    });
    inspectorToolbar.prepend(back);
  }
  A.guestRecoveryPending = true;
  A.guestAutosaveReady = false;
  A.guestRecoveryReadable = false;
  let interactionEpoch = 0;
  let changedModel = false;
  let restoring = false;
  const namedDraft = Boolean(window.ACS_AUTH.guestProjectId);
  const saveStatus = $('guestSaveStatus');
  const download = $('guestDownload');
  const options = $('guestOptions');
  const tools = $('guestTools');
  const viewToggle = $('guestViewToggle');
  const warning = $('guestWarning');
  const feedback = $('guestFeedback');
  let inviteLink = null;   // the designer invitation, while it is shown
  // steps: what he can press under it (showSteps); every refusal carries one, unless its way on already stands in the bar.
  const feedbackMessage = (text, steps = []) => {
    if (inviteLink) { inviteLink.remove(); inviteLink = null; }
    feedback.textContent = text;
    warning.hidden = !text;
    warning.dataset.inSheet = 'false';
    showSteps($('guestNext'), steps);
  };
  const closeOptions = (returnFocus = false) => {
    options.open = false;
    if (returnFocus) tools.focus();
  };
  const openPanel = tab => {
    closeOptions();
    A.setProjectPanelOpen?.(true);
    $(tab).click();
  };
  function syncViewButton(state = A.guestViewState?.()) {
    viewToggle.hidden = typeof A.guestView !== 'function' || !A.exportModel?.();
    const returnToExterior = ['cutaway','top','interior','detail'].includes(state?.mode);
    viewToggle.textContent = returnToExterior ? 'الواجهة' : 'كشف الدور';
    fitBar(banner);
  }
  viewToggle.addEventListener('click', () => {
    const mode = A.guestViewState?.()?.mode;
    chooseView(['cutaway','top','interior','detail'].includes(mode) ? 'exterior' : 'cutaway');
  });
  const openPlanStep = { text: 'افتح المخطط', press: () => $('guestPlan').click() };
  function chooseView(mode) {
    if (A.guestView?.(mode) === false) {
      feedbackMessage('لا يحتوي هذا النموذج على عناصر كافية لهذا المنظر. يمكنك فتح مخطط الدور.', [openPlanStep]);
    } else if (A.guestRecoveryReadable) {
      feedbackMessage('');
    }
    syncViewButton();
  }
  for (const [id, mode] of [['guestInterior','interior'], ['guestDetail','detail']]) {
    $(id).addEventListener('click', () => { closeOptions(true); chooseView(mode); });
  }
  syncViewButton();
  window.addEventListener('acs:guest-view', event => syncViewButton(event.detail));
  // Furniture is drawn for presentation only; the visitor may hide it and see the bare rooms.
  const stagingToggle = $('guestStaging');
  function syncStaging(state = A.stagingState?.()) {
    const drawn = Boolean(state?.ready && state.items);
    stagingToggle.hidden = !drawn;
    $('guestStagingNote').hidden = !drawn || !state.on;
    // a store without racks of its own is shown with some: they are not its capacity
    $('guestStagingNote').textContent = state?.illustrative
      ? 'الأثاث والمعدات والرفوف المعروضة للتوضيح فقط: ليست من التصميم ولا تدخل في ملفاته، ولا تمثل سعة تخزين.'
      : 'الأثاث والتشطيبات المعروضة للتوضيح فقط: ليست من التصميم ولا تدخل في ملفاته.';
    if(state?.bedNote)$('guestStagingNote').textContent+=' '+state.bedNote;
    stagingToggle.setAttribute('aria-pressed', String(Boolean(state?.on)));
    stagingToggle.textContent = state?.on ? 'إخفاء الأثاث' : 'إظهار الأثاث';
  }
  stagingToggle.addEventListener('click', () => {
    closeOptions(true);
    syncStaging(A.setStaging?.(!A.stagingState?.().on));
  });
  window.addEventListener('acs:guest-staging', event => syncStaging(event.detail));
  syncStaging();
  // «ليلاً» from anywhere, the facade too (launch test round 3, L3-20): the line under the
  // building has it in the storey views and the rooms; outside, this menu does.
  const nightToggle = $('guestNight');
  function syncNight() {
    nightToggle.hidden = typeof A.setGuestNight !== 'function' || !A.exportModel?.();
    nightToggle.setAttribute('aria-pressed', String(Boolean(A.guestNight?.())));
  }
  nightToggle.addEventListener('click', () => {
    closeOptions(true);
    A.setGuestNight?.(!A.guestNight?.());
    syncNight();
  });
  window.addEventListener('acs:guest-night', syncNight);
  window.addEventListener('acs:guest-view', syncNight);
  syncNight();
  const nativeSample = $('guestNativeSample');
  // Review 2026-12-08 (FM-16): the link opens the example in Apple's AR Quick Look, which only
  // an iPhone or iPad has; on Android or a computer it downloaded a .usdz nothing there opens.
  const quickLook = appleQuickLook();
  let referenceSample = '', apartmentReference = '';
  function matchesNativeSample() {
    const model = A.exportModel?.();
    if (!referenceSample || model?.meta?.acs_apartment?.source !== 'synthetic_sample') return false;
    const json = JSON.stringify(model);
    if (json === referenceSample) return true;
    // The native preview is the apartment's; the page may open on another sample (the villa).
    try { apartmentReference ||= JSON.stringify(A.sampleCopy?.('apartment') ?? null); } catch { return false; }
    return json === apartmentReference;
  }
  // Review 12: an example is not the visitor's design; saving it never takes the place of his
  // (trust/saved-design.mjs, which asks savedSubject and untouched below). The examples drawn
  // in this tab are known by their exact copy; anything else shown is the visitor's design.
  const exampleCopies = new Set();
  const rememberExample = () => {
    const model = A.exportModel?.();
    if (model?.meta?.acs_apartment?.source === 'synthetic_sample' || model?.meta?.acs_sample?.source === 'synthetic_sample' || model?.meta?.acs_warehouse?.sample === true) exampleCopies.add(JSON.stringify(model));
  };
  // A sample saved on this device as it was drawn (the apartment the page opened on before
  // 2026-12-11, or the villa): not the visitor's project. Known by being equal to a fresh copy.
  function untouchedSample(model) {
    const json = JSON.stringify(model);
    if (json === referenceSample || exampleCopies.has(json)) return true;
    // Each also as it was before its last change: it was saved then, and nobody changed it.
    for (const [kind, before] of [['villa'], ['villa', true], ['apartment'], ['apartment', true]]) {
      try { if (JSON.stringify(A.sampleCopy?.(kind, before)) === json) return true; } catch { /* no copy: not a sample */ }
    }
    return false;
  }
  function ownDesignShown() {
    const model = A.exportModel?.();
    if (!model) return false;
    const json = JSON.stringify(model);
    return json !== referenceSample && !exampleCopies.has(json);
  }
  nativeSample.addEventListener('click', event => {
    if (!matchesNativeSample()) {
      event.preventDefault();
      nativeSample.hidden = true;
      feedbackMessage('تخص المعاينة الأصلية العمارة التجريبية. يمكنك استكشاف هذه النسخة في الاستوديو.', [openPlanStep]);
    }
  });
  function facts() {
    const model = A.exportModel?.();
    const apartment = model?.meta?.acs_apartment;
    const villa = model?.meta?.acs_sample?.kind === 'villa' ? model : null;
    const region = $('guestFacts');
    const warehouse = model?.meta?.acs_warehouse;
    const site = model?.site;
    const demo = (apartment?.example_plot || warehouse?.example_plot) && site?.boundary_wall === true;
    region.hidden = !apartment && !villa && !demo;
    // Review 2026-12-08 (FM-17): «1 أدوار» and «12 شقق»; the numbers agree with their nouns.
    const count = (k, [one, two, few, many]) => k === 1 ? one : k === 2 ? two : k % 100 >= 3 && k % 100 <= 10 ? k + ' ' + few : k + ' ' + many;
    region.textContent = apartment
      ? `المبنى ${apartment.width_m} × ${apartment.depth_m} م · ${count(apartment.occupied_levels, ['دور واحد', 'دوران', 'أدوار', 'دورًا'])} · ${count(apartment.units_total, ['شقة واحدة', 'شقتان', 'شقق', 'شقة'])}`
      : villa ? villaFacts(villa, count) : '';
    if (westCore(apartment)) {
      const pair = document.createElement('bdi');
      pair.dir = 'ltr';
      pair.textContent = `${apartment.width_m} × ${apartment.depth_m}`;
      region.replaceChildren('المبنى المقترح ', pair, region.textContent.slice('المبنى '.length + pair.textContent.length));
    }
    showDraftReview(model, region);
    if (demo) {
      if (warehouse?.example_plot && Array.isArray(warehouse.building_rect)) {
        const [, , w, d] = warehouse.building_rect;
        region.textContent = `صالة التشغيل ${w} × ${d} م · التحميل للمركبات الخفيفة فقط`;
      }
      region.textContent += ` · أرض افتراضية للمثال ${site.w} × ${site.d} م مع سور وبوابات ومواقف`;
    }
    $('guestCreate').hidden = namedDraft && Boolean(apartment);
    $('guestNewDraft').hidden = !$('guestCreate').hidden;
    $('guestRevise').hidden = !namedDraft || !apartment;
    $('guestReviseExisting').hidden = namedDraft || !apartment;
    for (const id of ['guestRevise', 'guestReviseExisting']) {
      const revise = $(id);
      revise.textContent = westCore(apartment) ? 'تعديل الوصف' : id === 'guestRevise' ? 'تعديل التصميم' : 'تعديل التصميم الحالي';
      if (westCore(apartment)) revise.removeAttribute('aria-haspopup');
      else revise.setAttribute('aria-haspopup', 'dialog');
    }
    // A sample never replaces a named project: there the sheet links to the example instead.
    for (const id of ['guestVilla','guestExample','guestWarehouse']) $(id).hidden = namedDraft;
    $('guestExampleLink').hidden = !namedDraft;
    for (const id of ['guestPlan','guestExport','guestInterior','guestDetail','guestFloors']) $(id).hidden = !model;
  }
  // The villa's line: its plot and what stands on it, as its site gives them.
  function villaFacts(model, count) {
    const site = model.site || {}, features = Array.isArray(site.features) ? site.features : [];
    const stalls = features.filter(f => f?.kind === 'parking').reduce((n, f) => n + (Array.isArray(f.stalls) ? f.stalls.length : Number(f.stalls) || 0), 0);
    // Final audit 524 (X-1): one storey drawn is the ground floor of a two-storey villa; a
    // visitor who read «دور واحد» asked where the family sleeps.
    const drawn = model.meta.acs_sample.storeys_drawn || 1;
    return [`الأرض ${site.w} × ${site.d} م`, drawn === 1 ? 'الدور الأرضي فقط، وغرف النوم في الدور العلوي الذي لم يُرسم' : count(drawn, ['دور واحد', 'دوران', 'أدوار', 'دورًا']),
      features.some(f => f?.kind === 'pool') ? 'مسبح' : '', stalls ? count(stalls, ['موقف واحد', 'موقفان', 'مواقف', 'موقفًا']) : '',
      site.boundary_wall === true ? 'سور' : ''].filter(Boolean).join(' · ');
  }
  // The member's studio has no storage of its own (its scope is null): not an example's draft.
  const exampleDraft = /^acs_guest_apartment_20x25_v[12]$/.test(A_AUTH_SCOPE() || '');
  // The first sample a visitor sees (owner 2026-12-11, IMG_1070: «ما يجذب المستخدم جاي بدون
  // مواقف وأحواش وسور خارجي او مسبح»): the villa on its plot. The apartment's own link keeps it.
  const bootSample = exampleDraft ? 'residential' : 'villa';
  const SAMPLE_NAMES = { villa: 'فيلا تجريبية', residential: 'عمارة تجريبية', warehouse: 'مستودع تجريبي' };
  $('guestStorageNote').hidden = !exampleDraft;
  // Both routes must return to the same draft, even when the bar collapses.
  if (exampleDraft) {
    for (const id of ['guestSignin', 'guestSigninTop']) $(id).href = '/?signin=1&example=apartment-20x25';
  }
  document.addEventListener('click', event => {
    if (options.open && !options.contains(event.target)) closeOptions();
  });
  options.addEventListener('keydown', event => {
    if (event.key === 'Escape' && options.open) {
      event.preventDefault(); event.stopPropagation(); closeOptions(true);
    }
  });
  options.addEventListener('toggle', () => {
    if (!options.open) return;
    facts();
    nativeSample.hidden = !quickLook || !matchesNativeSample();
  });
  // The room card is optional presentation. Its failure must never stop the
  // draft recovery below, which gates every local write; taps then fall back
  // to the inspector.
  try { installGuestRoomCard(A); } catch { A.guestRoomCard = null; }
  // The tour of the rooms is presentation too: if it fails, the views stay in «•••».
  try { installGuestTour(A, { message: text => { if (text || A.guestRecoveryReadable) feedbackMessage(text, text ? [{ text: 'كشف الدور', press: () => chooseView('cutaway') }] : []); } }); } catch { A.guestTour = null; }
  // The phone's Back closes what is open before it leaves the page (ui/back-step.mjs). The
  // account's own page keeps its history itself (ui/member-studio.mjs).
  if (!member) {
    const on = (id, close) => ({ element: $(id), open: () => $(id)?.classList.contains('on'), close });
    const generated = ns => () => A[ns]?.panel?.close?.();
    installBackStep([
      { element: $('left'), open: () => innerWidth <= 820 && $('left')?.classList.contains('open'), close: () => { A.setProjectPanelOpen?.(false); $('panelToggle')?.focus(); } },
      { element: $('camBar'), open: () => innerWidth <= 820 && $('camBar')?.classList.contains('mobile-open'), close: () => $('mobileToolsToggle')?.click() },
      { element: options, open: () => options.open, close: () => closeOptions(true) },
      { open: () => A.guestViewState?.()?.mode === 'interior' && !A.walking?.(), close: () => chooseView('exterior') },
      { open: () => A.walking?.(), close: () => $('wExit')?.click() },
      { element: $('guestRoomCard'), open: () => $('guestRoomCard') && !$('guestRoomCard').hidden, close: () => A.guestRoomCard?.close() },
      on('acsWorkspace', () => A.workspace?.close?.()),
      on('rvPanel', generated('render')), on('bxPanel', generated('bim')), on('dcPanel', generated('docs')),
      on('pqPanel', generated('pbr')), on('adPanel', generated('archdetail')),
      on('noteModal', () => $('nmCancel')?.click()),
      on('acsA11yAlt', () => A.closeAccessibleAlternative?.()),
    ]);
  }
  const showProjects = () => openGuestProjectsDialog(A, A_AUTH_SCOPE()).catch(() => feedbackMessage('تعذّر عرض المشاريع المحفوظة على هذا الجهاز.', [{ text: 'أعد المحاولة', press: showProjects }]));
  $('guestProjects').addEventListener('click', () => {
    closeOptions(true); // the menu item itself will be hidden when the dialog closes
    showProjects();
  });
  // «مشروع جديد»: the ways to begin, then the visitor's own projects on this device.
  const startDialog = $('guestStartDialog');
  const closeStart = () => { if (startDialog.open) startDialog.close(); };
  async function showRecent() {
    const section = $('guestRecent'), list = $('guestRecentList');
    try {
      const { rows } = await listGuestProjects(A, A_AUTH_SCOPE());
      const mine = rows.filter(row => !row.sample && !row.empty && !row.unreadable).slice(0, 4);
      list.replaceChildren(...mine.map(row => {
        const item = document.createElement('li');
        const open = row.current && !row.behind, holder = open || !row.href ? document.createElement('div') : document.createElement('a');
        if (holder.tagName === 'A') holder.href = row.href;
        const name = document.createElement('b');
        name.textContent = row.name;
        const detail = projectDetail(open ? ['مفتوح الآن', row.facts].filter(Boolean).join(' · ') : row.facts || '');
        holder.append(name, detail);
        if (open) item.setAttribute('aria-current', 'true');
        item.append(holder);
        return item;
      }));
      section.hidden = !mine.length;
    } catch { section.hidden = true; }
  }
  $('guestStart').addEventListener('click', () => {
    closeOptions();
    facts();
    startDialog.showModal();
    ($('guestCreate').hidden ? $('guestNewDraft') : $('guestCreate')).focus();
    showRecent();
  });
  $('guestStartClose').addEventListener('click', closeStart);
  startDialog.addEventListener('click', event => {
    const box = startDialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) closeStart();
  });
  $('guestRecentAll').addEventListener('click', () => { closeStart(); showProjects(); });
  $('guestFloors').addEventListener('click', () => {
    openPanel('acsTabModel');
    $('floors').querySelector('button')?.focus();
  });
  $('guestPlan').addEventListener('click', () => {
    closeOptions();
    try {
      const floorKey = A.guestViewState?.()?.floorKey;
      const selected = /^F(-?\d+)$/.exec(floorKey || '');
      openGuestFloorPlan(A, selected ? Number(selected[1]) : 0);
    } catch {
      feedbackMessage('تعذّر فتح المخطط. يمكنك اختيار الطابق من خيارات المشروع.', [{ text: 'اختر الدور', press: () => $('guestFloors').click() }]);
    }
  });
  $('guestExport').addEventListener('click', () => {
    $('bJson').click();
    closeOptions(true);
  });
  download.addEventListener('click', () => $('bJson').click());
  const markUnsaved = () => { saveStatus.textContent = 'غير محفوظ على هذا الجهاز'; };
  // Review finding 22: the first time this load shows the visitor's own design (a
  // drawing, an opened file, an edit); an example is not his. Asked once the example
  // that is being drawn is known (sample() names it right after it is drawn).
  const previewShown = () => { if (!member && ownDesignShown()) journey('preview_shown', { surface: 'visitor' }); };
  function modelChanged() {
    // Recovery can replace the temporary sample while its floor sheet is open.
    const plan = $('guestPlanDialog');
    if (plan?.open) plan.close();
    nativeSample.hidden = true;
    facts();
    A.guestTour?.sync();
    // The member's model is his version, never a draft of this device.
    if (restoring || member) return;
    setTimeout(previewShown, 0);
    interactionEpoch++;
    changedModel = true;
    notice('مسودة محلية');
    hasProject(true);
    if (A.guestRecoveryReadable) {
      feedbackMessage('');
      A.guestAutosaveReady = true;
      markUnsaved();
    }
  }
  function failedRecovery() {
    A.guestRecoveryReadable = false;
    A.guestAutosaveReady = false;
    if (!changedModel) notice(namedDraft ? 'مشروع محلي' : SAMPLE_NAMES[bootSample]);
    saveStatus.textContent = 'غير محفوظ · تعذّرت قراءة التخزين المحلي';
    download.hidden = !A.exportModel?.();
    if (download.hidden) feedbackMessage('تعذّرت قراءة التخزين. يمكنك التصميم وتنزيل النتيجة.', [{ text: 'اكتب وصف مبناك', press: () => writeBrief() }]);
    else feedbackMessage('تعذّرت استعادة المسودة. نزّل النموذج للاحتفاظ به.');
  }
  const userIntent=event=>{
    if(event.target?.closest?.('#acsPanelMake input,#acsPanelMake textarea,#acsPanelMake select'))interactionEpoch++;
  };
  for(const event of ['input','change'])document.addEventListener(event,userIntent,true);
  banner.dataset.recovery='pending';
  const notice = text => { $('acsGuestStatus').textContent = text; };
  for (const id of member ? ['genLLM'] : ['genLLM', 'bNotesApply']) {
    const button = $(id);
    if (!button) continue;
    button.disabled = true;
    button.setAttribute('aria-disabled', 'true');
    button.title = 'تتوفر خدمة الذكاء في مساحة الحساب.';
  }
  // «تنفيذ التعديلات» asks the AI: it is never started from this page. The visitor is
  // told where it lives; the member's notes travel as text to his own written edit.
  const notesHint = $('notesApplyHint');
  if (notesHint && !member) {
    notesHint.textContent = 'تنفيذ الملاحظات بالذكاء الاصطناعي يكون من حسابك: سجّل الدخول، وافتح مشروعك، واكتبها في «تعديل بالكتابة».';
    notesHint.hidden = false;
  }
  $('genLLM').hidden = true;
  // The device draws apartment buildings, never a villa: the list names what it draws.
  const dwelling = document.querySelector('#bType option[value="residential"]');
  if (dwelling) dwelling.textContent = 'عمارة سكنية';
  // The field is named for what the visitor describes, a building, whichever kind (round 4, D).
  const descriptionLabel = document.querySelector('label[for="descText"]');
  if (descriptionLabel) descriptionLabel.textContent = 'وصف المبنى';
  $('descText').placeholder = 'عمارة سكنية بعرض 20 م وعمق 25 م، أرضي وأول وثانٍ. شقتان في كل دور، وفي كل شقة ثلاث غرف نوم وصالة ومطبخ وحمام عائلي وحمام خاص ودورة مياه للضيوف.';
  // Building size is its own pair of fields, separate from the land (owner decision 3).
  // No field is prefilled: an empty field is a question, never a value (owner decision 1).
  const siteRow = $('siteW').closest('.fld');
  const buildingRow = document.createElement('div');
  buildingRow.className = 'fld';
  buildingRow.id = 'guestBuildingFields';
  buildingRow.innerHTML = '<div><label for="bldW">عرض المبنى (م)</label><input id="bldW" type="number" min="0" step="any" inputmode="decimal" placeholder="من الوصف"></div>'
    + '<div><label for="bldD">عمق المبنى (م)</label><input id="bldD" type="number" min="0" step="any" inputmode="decimal" placeholder="من الوصف"></div>';
  (siteRow || $('siteW')).before(buildingRow);
  for (const [id, label, placeholder] of [['siteW','عرض الأرض (م)','اختياري'],['siteD','عمق الأرض (م)','اختياري'],['nFloors','الأدوار مع الأرضي','من الوصف']]) {
    const input = $(id), caption = document.querySelector('label[for="' + id + '"]');
    if (caption) caption.textContent = label;
    input.defaultValue = '';
    input.value = '';
    input.placeholder = placeholder;
  }
  const local = $('genText');
  local.textContent = 'معاينة مسودة على جهازي';
  // The original ghost hover style leaves white text on a pale background
  // after a tap, including when scrolling back from the confirmation card.
  local.classList.remove('acs-u-05', 'ghost');
  local.classList.add('btn', 'g');
  // Final audit 524 (UX-2): the visitor's one action sits under the description he writes,
  // above the optional sizes: under them it was below the fold on a phone, and on a
  // desktop the status strip cut it.
  ($('impFile')?.closest('label') || $('genLLM')).before(local);
  const review = document.createElement('section');
  review.id = 'guestClarifications';
  review.className = 'cw-brief-review';
  local.before(review);
  const guestFields = ['bldW','bldD','siteW','siteD','nFloors'].map(id => $(id));
  const decisions = installDecisions(review, $('descText'), { guest: true, guestSubmit: local, guestFields, context: () => ({levels: $('nFloors').value, landKnown: Number($('siteW').value) > 0 && Number($('siteD').value) > 0}) });
  // The size boxes answer the land's question too: the count of questions follows them.
  for (const input of guestFields) input?.addEventListener('change', () => decisions.render());
  $('nFloors').addEventListener('input', decisions.render);
  decisions.render();
  let putBack = '', putChanges = [];   // the last description this page put in the box itself, and the refused changes in it
  let sent = '';   // the last words he sent from the box: what is typed after them is kept when the box is filled again
  local.addEventListener('click', event => {
    sent = $('descText').value.trim();
    // «أضف مطعم في الدور الأرضي» over his own building is a change to it, not a restaurant of its own.
    const shown = A.exportModel?.();
    if (shown?.meta?.acs_apartment && changeOf($('descText').value, shown) === 'sure') return;
    try { decisions.check({quick:true}); }
    catch (error) {
      event.preventDefault(); event.stopImmediatePropagation();
      decisions.errorMessage(error.message);
    }
  }, true);
  // «فهمنا: …» before anything is drawn (ui/guest-confirm-card.mjs, one card for both studios).
  const briefGuide = 'اكتب وصف المبنى ثم راجع الموجز قبل الرسم.';
  const card = installConfirmCard({ place: node => local.after(node), description: $('descText'),
    again: () => $('genText').click(), said: text => { $('status').textContent = text || briefGuide; } });
  const { hide: hideConfirm, edit: editConfirm, ask: askQuestion, askConflict } = card;
  // A value the visitor chose where the description and a field disagree.
  A.guestFieldPreference = {};
  A.confirmGuestApartment = card.confirm;
  A.confirmGuestWarehouse = card.confirmWarehouse;
  // A summary of an earlier description is never drawn after the visitor changes it.
  for (const id of ['descText','bldW','bldD','siteW','siteD','nFloors','bType'])
    $(id)?.addEventListener('input', () => { A.guestFieldPreference = {}; if (card.open) editConfirm(); });
  // Review finding 22: the first character the visitor types in the brief, or a file he opens.
  $('descText')?.addEventListener('input', event => { if (event.isTrusted && event.target.value.trim()) journey('brief_started', { surface: 'visitor' }); });
  // Audit UXF-08: the visitor may choose any sign-in link.
  // After a refused change the box holds the change alone: his description goes with it (changeSteps).
  let refusedText = '';
  $('descText')?.addEventListener('input', () => { refusedText = ''; });
  document.addEventListener('click', event => {
    if (event.target?.closest?.('#guestIntro') && $('guestIntroBrief').value.trim()) return;   // the first page's words: boot/landing.js
    carryGuestBrief(event, refusedText ? { value: refusedText } : $('descText'),
      text => feedbackMessage(text, copySteps(refusedText || $('descText').value, writeAgain)));
  }, true);
  const upload = $('impFile');
  upload.addEventListener('change', () => { if (upload.files?.length) journey('brief_started', { surface: 'visitor' }); });
  upload.accept = '.json,.dxf,application/json';
  const uploadLabel = document.querySelector('label[for="impFile"]');
  // The label starts with its icon (audit VB-08); the words are its first text node.
  const uploadWords = uploadLabel && [...uploadLabel.childNodes].find((n) => n.nodeType === 3 && n.textContent.trim());
  if (uploadWords) uploadWords.textContent = ' أو افتح ملف مشروع (JSON أو DXF) ';
  const serverSettings = $('llmURL')?.closest('.fld');
  if (serverSettings) serverSettings.hidden = true;
  const sub = document.querySelector('#left header .sub');
  if (sub) sub.textContent = 'يبقى كل شيء على جهازك';
  const firstNote = document.querySelector('#acsPanelMake > .note');
  if (firstNote) firstNote.textContent = 'ارسم عمارة أو مستودعًا على جهازك. لتصميم فيلا، اكتب وصفك ثم سجّل مجانًا.';

  function sample(kind, initial = false) {
    hideConfirm();
    if (!initial) modelChanged();
    if (kind === 'warehouse') $('loadWarehouse').click();
    else if (kind === 'villa') A.showVillaExample();
    else A.showExample();
    rememberExample();
    if (A.setProjectPanelOpen && innerWidth <= 820) A.setProjectPanelOpen(false);
    const text = SAMPLE_NAMES[kind] || SAMPLE_NAMES.residential;
    notice(text); facts(); syncViewButton();
    $('status').textContent = text;
    if (A.residentialQuality) A.residentialQuality.apply(A.exportModel()).catch(() => {});
  }
  for (const [id, kind] of [['guestVilla','villa'],['guestExample','residential'],['guestWarehouse','warehouse']]) {
    $(id).addEventListener('click', () => { closeStart(); sample(kind); });
  }
  writeBrief = () => {
    closeStart();
    openPanel('acsTabMake');
    $('descText').focus();
  };
  $('guestCreate').addEventListener('click', writeBrief);
  // What he wrote on the first page, in the description's own box, drawn when he asked for that.
  // It waits for his saved project to come back first: that fills the same box, and words put there
  // before it would leave the project closed. A saved description stays above words he did not send.
  // Until then boot/landing.js keeps them, for a reload or a link pressed meanwhile.
  takeWords = (words, draw, show = draw) => {
    const early = window.ACS_LANDING, soon = 'وصلنا وصفك، نفتحه الآن…';
    // Back on a page whose words a later page has used: the description's text, only where it has none.
    if (early?.old) return whenRestored(() => {
      const box = $('descText');
      early.old = false; early.words = ''; early.keep('');
      if (!box.value.trim()) { box.value = words; box.dispatchEvent(new Event('input', { bubbles: true })); }
    });
    journey('brief_started', { surface: 'visitor' });
    if (early) { early.words = words; early.keep?.(words, draw ? 'try' : show ? 'close' : 'sample'); }
    const before = $('acsGuestStatus').textContent;
    if (draw) notice(soon);   // the example behind the card is not the answer to his press
    whenRestored(() => {
      if ($('acsGuestStatus').textContent === soon) notice(before);
      if (early) early.words = '';
      const box = $('descText'), kept = draw ? '' : box.value.trim();
      box.value = kept && kept !== words ? kept + '\n' + words : words;
      box.dispatchEvent(new Event('input', { bubbles: true }));
      early?.used?.();
      if (show) { closeStart(); openPanel('acsTabMake'); }
      if (!draw) return;
      decisions.render();   // now, not a moment after the words: it says whether the device draws this
      if (local.getClientRects().length) { local.focus({ preventScroll: true }); local.click(); }
      else {   // a villa, or a use the device does not draw: the way on is the panel's own link
        review.scrollIntoView({ block: 'start' });
        review.querySelector('a[href^="/?signin=1"]')?.focus({ preventScroll: true });
      }
    });
  };
  // Back from the sign-up card without an account: his description is here, not lost, in the first
  // page's box when that is the page he came back to.
  const firstPage = document.documentElement.classList.contains('acs-landing') ? $('guestIntroBrief') : null;
  // (Words this page kept itself are on their way: the copy a link took stays for Forward.)
  const own = window.ACS_LANDING?.words && !window.ACS_LANDING.old;
  const broughtBack = !own && returnGuestBrief(firstPage || $('descText')) && !firstPage;
  if (broughtBack) openPanel('acsTabMake');
  const revisionDialog = $('guestRevisionDialog');
  const revisionText = $('guestRevisionText');
  const revisionError = $('guestRevisionError');
  // The description box, open and ready to edit; with a text, that text is in it.
  const writeAgain = (text, changes) => {
    if (revisionDialog.open) revisionDialog.close();
    feedbackMessage('');
    if (refusalShown) { refusalShown = false; $('status').textContent = briefGuide; }
    writeBrief();
    const box = $('descText');
    // his unsent words are the lines neither he sent nor this page put there
    const known = (sent + '\n' + putBack + '\n' + (text || '')).split('\n').map(line => line.trim());
    const unsent = box.value.trim() === sent ? '' : box.value.split('\n').map(line => line.trim()).filter(line => line && !known.includes(line)).join('\n');
    if (changes) putChanges = changes;
    if (text) { putBack = text; box.value = text + (unsent && !text.includes(unsent) ? '\n' + unsent : ''); box.dispatchEvent(new Event('input', { bubbles: true })); }
    box.setSelectionRange(box.value.length, box.value.length);
  };
  const editStep = { id: 'guestEditBrief', text: 'عدّل الوصف', press: () => writeAgain() };
  const openRevision = () => {
    closeOptions(true);
    const a = A.exportModel?.()?.meta?.acs_apartment;
    if (westCore(a)) {
      writeBrief();
      editDraftBrief(a, $('descText'));
      return;
    }
    facts();
    $('guestRevisionFacts').textContent = $('guestFacts').textContent;
    revisionText.value = '';
    revisionError.hidden = true;
    showSteps($('guestRevisionNext'));
    revisionDialog.showModal();
    revisionText.focus();
  };
  for (const id of ['guestRevise','guestReviseExisting']) $(id).addEventListener('click', openRevision);
  const reviseStep = { id: 'guestReviseAgain', text: 'اكتب تعديلًا آخر', press: openRevision };
  // A change the draft does not make, or not all of it: said in the bar, and in the dialog it was written in, with the ways on.
  let drawnStore = null;   // the description his warehouse was drawn from, which the drawing does not keep
  const store = model => JSON.stringify(model?.meta?.acs_warehouse);
  const refusedChange = (message, change) => {
    const shown = A.exportModel?.(), drawnFrom = drawnStore && drawnStore.store === store(shown) ? drawnStore.text : '';
    const way = changeSteps(change, shown, { write: writeAgain, drawnFrom, earlier: stillThere($('descText').value, putChanges), apply: (part, left) => {
      const result = A.reviseGuestApartment(part);
      if (!result.ok) return;
      putChanges = putChanges.filter(one => one !== change);   // done in part: what is left of it is said below
      if (revisionDialog.open) revisionDialog.close();
      if (left) refusedChange([result.note, 'لم ننفّذ: «' + left + '».'].filter(Boolean).join(' '), left);
    } });
    // Nothing to change is no refusal of his building: he is given the box to write another change in.
    const steps = /لم يتغيّر شيء/.test(message) ? [reviseStep] : way.steps;
    feedbackMessage(message, steps);
    showSteps($('guestRevisionNext'), steps === way.steps ? steps.map(({ id, ...step }) => step) : []);
    refusedText = way.text;
  };
  $('guestCancelRevision').addEventListener('click', () => revisionDialog.close());
  $('guestRevisionForm').addEventListener('submit', event => {
    event.preventDefault();
    // Said in the page's own words: the browser's English «Please fill out this field» never shows (round 4, F).
    if (!revisionText.value.trim()) {
      revisionError.textContent = 'اكتب التعديل الذي تريده أولاً.';
      revisionError.hidden = false;
      showSteps($('guestRevisionNext'));
      revisionText.focus();
      return;
    }
    const result = A.reviseGuestApartment(revisionText.value.trim());
    if (result.ok) revisionDialog.close();
    else {
      revisionError.textContent = result.message;
      revisionError.hidden = false;
      revisionText.focus();
    }
  });
  for (const [id, label] of [['loadExample','عمارة تجريبية'],['loadWarehouse','مستودع تجريبي']]) {
    $(id).addEventListener('click', () => { rememberExample(); notice(label); $('status').textContent = label; facts(); });
  }
  const designerInvite = brief => {
    if (globalThis.ACS_API?.previewSignIn && decisions.showPreviewRoute()) {
      feedbackMessage('توزيعات الضيف لا تغطّي هذا الطلب. يمكنك متابعة التصميم بوصفك الأصلي.');
      return;
    }
    feedbackMessage('يرسم المولّد على جهازك العمائر السكنية والمستودعات فقط. سجّل الدخول لتجربة التصميم الكامل بالذكاء الاصطناعي وراجع التكلفة قبل التأكيد.');
    // Only carry the text when the visitor actually follows the sign-in link.
    const link = document.createElement('a');
    link.id = 'guestDesignerInvite'; link.href = '/?signin=1'; link.className = 'guest-invite';
    link.textContent = 'سجّل مجانًا وصمّم بوصفك';
    feedback.after(link);
    inviteLink = link;
    // On a phone the open project sheet covers this banner: the visitor saw one cut line
    // and no way on. The sheet closes and the way on takes the focus; the description stays.
    if (innerWidth <= 820) { A.setProjectPanelOpen?.(false); link.focus?.(); }
  };
  // Review 2026-12-08 (FM-6): a refusal stays in the bar until the next request starts (on
  // a phone the villa refusal stayed above the apartment's question), and it is said once:
  // on a desktop the status line under the form repeated it beside the bar.
  let refusalShown = false;
  // The sign-in route and its explanation belong to the previous description.
  // Clear both as soon as the guest starts a different brief.
  $('descText').addEventListener('input', () => {
    if (inviteLink) { feedbackMessage(''); refusalShown = false; $('status').textContent = briefGuide; }
  });
  const refusal = show => {
    show();
    refusalShown = true;
    // On a phone the reason stood small and grey at the foot of the open sheet, with nothing to press
    // (visitor check 2026-12-29): the sheet closes, the bar says it, and the first way on takes the focus.
    // A preview build's way on stands in the sheet itself: there it stays open.
    if (innerWidth <= 820 && !document.querySelector('#left .guest-preview-route')?.offsetParent) {
      A.setProjectPanelOpen?.(false);
      (inviteLink || $('guestNext').firstElementChild)?.focus?.();
    }
    $('status').textContent = 'لم يُرسم شيء: السبب في الشريط أعلى الصفحة.';
  };
  document.addEventListener('click', event => {
    if (refusalShown && event.target?.closest?.('#genText')) { refusalShown = false; refusedText = ''; feedbackMessage(''); $('status').textContent = briefGuide; }
  }, true);
  window.addEventListener('acs:local-generation', event => {
    const result = event.detail;
    if (!result?.ok) {
      // A missing value is a question in the card, not an error banner.
      if (result?.conflicts?.length) { askConflict(result.conflicts); return; }
      if (result?.question) { askQuestion(result.message, result.missing, { proposal: result.proposal, answers: result.answers, designer: result.designer }); return; }
      // Audit 2026-11-29 (UXF-02): a villa brief, even the product's own «فيلا عائلية»
      // example, ended in a roof-engine error. The generator on this device draws
      // apartment buildings and warehouses; any other building goes to the AI
      // designer, free with an account, carrying the brief the visitor wrote.
      const brief = (document.getElementById('descText')?.value || '').trim();
      // Review finding 22: the failure's own code (an empty brief is a prompt, not one).
      if (!result?.empty) journey('failed', { surface: 'visitor', code: result?.code
        || (result?.unsupported || result?.designer || OTHER_BUILDING.test(brief) ? 'LOCAL_PROGRAM_UNSUPPORTED' : 'LOCAL_GENERATION_FAILED') });
      // A brief the device has no plan for (a list of rooms, an office block) is invited the
      // same way: it is never drawn as a row of boxes, and never ends in an engine message.
      // A clinic or a hospital is closed during the trial on every path (FB-01): the visitor
      // is told so in his own words, and not invited to sign up for a design he cannot get.
      // A change to the drawing on screen, and words that name no building, are answered as what
      // they are: never with an invitation to sign up (audit 2026-12-25), unless the answer itself sends
      // him to the designer (a change to the example villa, or to a file he opened).
      // Its ways on hold his description and the change, never the change alone (visitor check 2026-12-29).
      const change = result?.change && revisionDialog.open ? revisionText.value.trim() : brief;
      const shown = A.exportModel?.();
      if (result?.change || result?.designer && shown?.meta?.acs_apartment
        && (result.code === 'LOCAL_BUILDING_NOT_NAMED' || changeOf(brief, shown) && !statesProgram(brief))) {
        refusal(() => refusedChange(result.message, change)); return; }
      if (result?.code === 'LOCAL_BUILDING_NOT_NAMED') {
        refusal(() => { if (result.designer) { designerInvite(brief); feedback.textContent = result.message; } else feedbackMessage(result.message, [editStep]); }); return; }
      const closed = closedRequest(brief);
      if (closed) { refusal(() => feedbackMessage(closedMessage(brief, closed), [editStep])); return; }
      if (result?.unsupported || OTHER_BUILDING.test(brief)) { refusal(() => designerInvite(brief)); return; }
      // An apartment size this free layout cannot draw: said plainly, with the way on (L3-3).
      if (result?.designer) { refusal(() => { designerInvite(brief); feedback.textContent = result.message; }); return; }
      // An empty brief is a prompt, not a refusal: the form says it too, beside the field (round 4, F).
      if (result?.empty) { feedbackMessage(result.message, [{ ...editStep, text: 'اكتب الوصف' }]); refusalShown = true; return; }
      refusal(() => feedbackMessage(result?.message || 'تعذّر إنشاء التصميم. راجع وصف المبنى.', [editStep]));
      return;
    }
    hideConfirm();
    journey('plan_drawn', { surface: 'visitor', kind: 'quick' });
    // A change made in part names what it left undone: the ways on stand under that too.
    const note = result.note || '', revision = result.building?.meta?.acs_apartment?.last_revision;
    const left = undoneIn(note) ? leftUndone(revision) : '';
    drawnStore = result.building?.meta?.acs_warehouse ? { store: store(result.building), text: $('descText').value.trim() } : null;
    refusedText = '';
    if (A.guestRecoveryReadable) {
      if (left) refusedChange(note, left);
      // A first drawing that leaves out what he wrote (a warehouse's second storey) goes back to his words, or on to the designer.
      else feedbackMessage(note, !note ? [] : revision ? (/لم نفهم من كلامك|بقي الفناء/.test(note) ? [reviseStep] : [])
        : [editStep, ...(/المسودة المجانية/.test(note) ? [DESIGNER_STEP] : [])]);
    }
    // Final audit UX-6: a short title leaves room on a phone for the save line beside it,
    // which already says where the draft is kept («محفوظ محلياً على هذا الجهاز»).
    notice(westCore(result.building?.meta?.acs_apartment) ? 'مسودة مبدئية' : 'مسودتك المجانية');
    facts(); syncViewButton();
    if (innerWidth <= 820) {
      A.setProjectPanelOpen?.(false);
      $('guestPlan').focus();
    }
  });
  // An opened plan closes the sheet on a phone, and the line that says what the device
  // assumed stays inside it. It is said again here, beside the drawing.
  window.addEventListener('acs:local-import', event => {
    const { assumed, failed } = event.detail || {};
    if (!(assumed || failed) || !A.guestRecoveryReadable) return;
    // The bar went on saying the earlier file was drawn while the new one had not opened (checker,
    // 26 December). A phone's open sheet says it under the file field, so the bar waits behind it.
    feedbackMessage(assumed || 'لم نفتح الملف. ' + failed + ' بقي الرسم المعروض كما كان.', assumed ? [] : [{ text: 'اختر ملفًا آخر', press: () => upload.click() }]);
    if (failed) warning.dataset.inSheet = String(innerWidth <= 820);
  });
  // What the local save holds, named in the bar's save line (trust/wiring.js).
  const savedSubject = () => (ownDesignShown() || A.engineerNotes?.().length ? 'draft' : 'example');
  A.guestWorkspace = { contract: 'acs-local-guest/1', localOnly: true, storageScope: A_AUTH_SCOPE(), sample, modelChanged, savedSubject, untouched: untouchedSample };
  // What a save did with the designs on this device (trust/saved-design.mjs).
  const changed = $('guestDraftChanged');
  document.addEventListener('acs:design-kept', () => {
    const said = 'حفظنا تصميمك السابق مشروعًا مستقلًا، وتجده في «مشاريعي على هذا الجهاز».';
    if (!feedback.textContent.includes(said)) feedback.textContent = [feedback.textContent, said].filter(Boolean).join(' ');
    warning.hidden = false;
  });
  document.addEventListener('acs:design-behind', () => feedbackMessage('هذا مثال للعرض. تصميمك محفوظ كما هو، وتعود إليه من «مشروع جديد».'));
  document.addEventListener('acs:draft-changed', event => {
    const said = ['حُفظ في نافذة أخرى على هذا الجهاز تصميم أحدث لهذا المشروع، فلم نحفظ فوقه.', event.detail?.here ? CHANGES_HERE : ''].filter(Boolean).join(' ');
    if (!changed.hidden && feedback.textContent === said) return;
    feedbackMessage(said); changed.hidden = false;
  });
  $('guestOpenNewer').addEventListener('click', event => { event.preventDefault(); location.reload(); });
  $('guestKeepHere').addEventListener('click', async event => {
    event.target.disabled = true;
    try { location.assign((await A.persistence.keepApart()).href); }
    catch { event.target.disabled = false; feedbackMessage('تعذّر حفظه على هذا الجهاز. نزّل ملف المشروع للاحتفاظ به.'); download.hidden = false; }
  });
  if (member) {
    // No draft is read and none is ever written: recovery stays pending for good, which
    // refuses every local save (trust/wiring.js), and this page has no storage scope.
    try {
      restoring = true;
      try { openMemberStudio(member, { notice, saveStatus, feedbackMessage, facts, syncViewButton }); } finally { restoring = false; }
      facts(); syncViewButton();
    } catch {
      // The way back is already in the bar (it is placed before the model is read).
      feedbackMessage('تعذّر فتح مجسّم مشروعك في هذه الصفحة. عد إلى مشروعك: مجسّم النسخة المعتمدة وملفاتها هناك كما هي.');
    } finally {
      banner.dataset.recovery = 'complete';
      for (const event of ['input','change']) document.removeEventListener(event, userIntent, true);
    }
    return;
  }
  // Named drafts start empty. Legacy and example links keep their preview.
  let timer;
  try {
    const recovery = A.persistence.recover();
    if (namedDraft) {
      notice('مشروع محلي');
      $('status').textContent = briefGuide;
      facts();
      openPanel('acsTabMake');
    } else {
      restoring = true;
      try { sample(bootSample, true); } finally { restoring = false; }
    }
    const freshExample = A.exportModel?.();
    if (freshExample?.meta?.acs_apartment?.source === 'synthetic_sample' || freshExample?.meta?.acs_sample?.source === 'synthetic_sample') referenceSample = JSON.stringify(freshExample);
    saveStatus.textContent = 'جارٍ استعادة المسودة…';
    timer=setTimeout(()=>{
      banner.dataset.recoveryStatus='slow';
      if(interactionEpoch===0)saveStatus.textContent='استعادة المسودة مستمرة…';
    },1500);
    const recovered = await recovery;
    const recoveredModel = recovered?.ok && recovered.project?.model;
    if (!recoveredModel && recovered?.code !== 'NO_RECORDS') {
      failedRecovery();
      return;
    }
    A.guestRecoveryReadable = true;
    if (interactionEpoch !== 0) {
      A.guestAutosaveReady = changedModel;
      markUnsaved();
      return;
    }
    if (recoveredModel && !namedDraft && !recovered.project.notes?.length && untouchedSample(recoveredModel)) {
      // An example saved untouched is not the visitor's project: today's first sample stays.
      markUnsaved();
      notice(SAMPLE_NAMES[bootSample]);
      hasProject(false);
    } else if (recoveredModel) {
      restoring = true;
      try { A.restoreProject(recovered.project, { saved: true }); } finally { restoring = false; }
      decisions.afterGuestRecovery();
      saveStatus.textContent = 'استُعيد من هذا الجهاز';
      // The untouched example is saved like any draft; it is not the visitor's project,
      // and the bar names it as the example it is.
      const example = matchesNativeSample() && savedSubject() === 'example';
      notice(example ? SAMPLE_NAMES[bootSample] : window.ACS_AUTH.savedBeforeLaunch ? 'مسودة من نسخة سابقة للموقع' : 'استُعيد المشروع المحلي'); facts(); syncViewButton();
      hasProject(!example);
      if (!example) previewShown();
      if (A.setProjectPanelOpen && innerWidth <= 820) A.setProjectPanelOpen(false);
    } else {
      markUnsaved();
      notice(namedDraft ? 'مشروع جديد' : SAMPLE_NAMES[bootSample]);
      if (!namedDraft) hasProject(false);
    }
    A.guestAutosaveReady = true;
  } catch {
    failedRecovery();
  } finally {
    clearTimeout(timer);A.guestRecoveryPending=false;banner.dataset.recovery='complete';
    for(const event of ['input','change'])document.removeEventListener(event,userIntent,true);
    // The sample that opens with the page closed the panel over his words: they are what he came back to.
    if(broughtBack)openPanel('acsTabMake');
  }
}
// The member's model tools (owner 2026-12-02). The project's name and version take the
// place of the visitor's draft status, «العودة إلى مشروعي» the place of «مشروع جديد»
// and «دخول»; the description tab, the local-save block and the device's projects are
// not offered (styles/guest-workspace.css, body.acs-member-studio).
function openMemberStudio(member, ui) {
  // Owner 2026-12-17: on the account's own page (ui/member-studio.mjs), which puts up his
  // approved version or his designer's draft itself and returns to the workspace's steps.
  if (typeof member.attach === 'function') return member.attach(ui);
  const version = member.version, name = member.project_name || 'مشروعي';
  // The way back first: it is there whatever happens to the model below.
  const leave = () => { location.replace('/'); };
  const back = document.createElement('button');
  back.id = 'memberBack'; back.type = 'button'; back.textContent = 'العودة إلى مشروعي';
  back.addEventListener('click', leave);
  $('guestStart').before(back);
  ui.notice(name);
  ui.saveStatus.textContent = 'النسخة ' + version + ' المعتمدة · للعرض فقط';
  const building = JSON.parse(sessionStorage.getItem(member.model_key));
  if (!building || typeof building !== 'object' || !Array.isArray(building.levels) || !building.floors) throw new Error('model');
  // The panel: «النموذج» and «العرض» only, under the project's own name.
  const heading = document.querySelector('#left header h1');
  if (heading?.firstChild) heading.firstChild.textContent = 'أدوات المجسّم ';
  const sub = document.querySelector('#left header .sub');
  if (sub) sub.textContent = name + ' · النسخة ' + version + ' المعتمدة · للعرض فقط';
  const dock = document.querySelector('#panelToggle .mobile-label');
  if (dock) dock.textContent = 'الطبقات والأدوات';
  for (const id of ['acsLocalH','acsSaveState','acsTabState','acsRecoverBox','acsRestoreState','acsLocalNote'])
    $(id)?.classList.add('acs-member-off');
  for (const id of ['acsSaveNow','acsRestoreBackup','acsClearLocal']) $(id)?.closest('.row')?.classList.add('acs-member-off');
  const body = document.querySelector('#left .body');
  if (body && !$('memberStudioNote')) {
    const note = document.createElement('p');
    note.id = 'memberStudioNote'; note.className = 'note';
    note.textContent = 'هذه أدوات عرض لمجسّم النسخة ' + version + ' المعتمدة من مشروعك. ما تغيّره هنا (ألوان، صور، طبقات، مقاطع) يبقى ما دامت هذه الصفحة مفتوحة، ولا يُحفظ في مشروعك ولا يغيّر نسختك.'
      // Honest about what this studio does not draw: the plot's own features stay in the approved 3D.
      + (Array.isArray(building.site?.features) && building.site.features.length ? ' عناصر الموقع خارج المبنى (كالمسبح والحديقة والمظلّة والبوابات) لا تُرسم في هذه الأدوات؛ تجدها في «عرض المجسّم ثلاثي الأبعاد» وفي المخططات.' : '');
    body.prepend(note);
  }
  const finishes = document.querySelector('#doorbox .hintline');
  if (finishes && !$('memberFinishNote')) {
    const note = document.createElement('div');
    note.id = 'memberFinishNote'; note.className = 'hintline';
    note.textContent = 'الألوان والصور التي تضعها هنا لا تُحفظ في مشروعك. للاحتفاظ بما تراه نزّل صورة أو ملف GLB من تبويب «العرض».';
    finishes.after(note);
  }
  // Engineer notes: «تنفيذ التعديلات» would ask the AI. From here the unexecuted notes go,
  // as text, to «تعديل بالكتابة» in the project, where the cost is confirmed before it is sent.
  const apply = $('bNotesApply'), hint = $('notesApplyHint');
  if (apply) {
    apply.textContent = 'انقلها إلى «تعديل بالكتابة» في مشروعي';
    apply.removeAttribute('title');
    apply.onclick = () => {
      const pending = (A.engineerNotes?.() || []).filter(note => !note.done);
      if (!pending.length) { $('status').textContent = 'لا توجد ملاحظات بانتظار التنفيذ. فعّل «وضع التحديد والتعليق» واكتب ملاحظتك على العنصر أولًا.'; return; }
      const lines = pending.map((note, i) => (i + 1) + '. ' + note.kind + ' · ' + note.layer + ' · الدور ' + note.floor + ' · ' + note.room + ': ' + note.text);
      try { sessionStorage.setItem(member.notes_key, ('نفّذ ملاحظات المهندس التالية على التصميم، مع الحفاظ على المتطلبات المؤكدة والأقفال وعدم حذف الغرف:\n' + lines.join('\n')).slice(0, 4000)); }
      catch { $('status').textContent = 'تعذّر نقل الملاحظات من هذا المتصفح. اضغط «تصدير» لتنزيلها نصًا، ثم الصقها في «تعديل بالكتابة» في مشروعك.'; return; }
      leave();
    };
  }
  if (hint) {
    hint.textContent = 'لا يُرسل شيء من هذه الصفحة. تُنقل ملاحظاتك غير المنفّذة نصًا إلى «تعديل بالكتابة» في مشروعك؛ هناك ترى تكلفة التعديل وتؤكّده قبل إرساله.';
    hint.hidden = false;
  }
  A.setModel(building);
  $('status').textContent = 'فُتح مجسّم النسخة ' + version + ' من مشروعك، للعرض فقط.' + (innerWidth <= 820 ? ' اضغط «الطبقات والأدوات» للطبقات والمقطع والتصدير.' : '');
  if (A.setProjectPanelOpen && innerWidth <= 820) A.setProjectPanelOpen(false);
  $('acsTabModel')?.click();
}
// «دخول» sits in the bar only while every action label still fits beside it.
// Fonts differ between phones (and test machines), so the fit is measured, not
// guessed from the width; sign-in stays in «•••» and in the first-visit card.
function fitBar(banner) {
  try { fitBarNow(banner); } catch {}
}
function fitBarNow(banner) {
  const signin = banner?.querySelector?.('#guestSigninTop');
  if (!signin) return;
  const cut = () => [...banner.querySelectorAll('.guest-controls > button')]
    .some(b => b.offsetParent && b.scrollWidth > b.clientWidth + 1);
  signin.hidden = false;
  if (cut()) signin.hidden = true;
  if (!banner.dataset.fitBound) {
    banner.dataset.fitBound = '1';
    let frame = 0;
    window.addEventListener('resize', () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(() => fitBar(banner)); });
    document.fonts?.ready?.then(() => fitBar(banner)).catch(() => {});
  }
}
// Audit 2026-11-29 (UXF-01): a first visit opened straight into the sample
// building, with no word on what ACS does and no visible way to sign up.
// Owner 2026-12-05: «ابغى صورة واجهة الزائر بالصورة شبه الحقيقيه مع مخططها». The
// first thing a visitor sees is a real result: the near-real picture of a villa
// and the plan sheet of the same design, both made by ACS, with the way in beside
// them. It is the home page of a visitor who has no project on this device; one
// who has a project sees it once, then opens on the project. Once left, it stays
// away for the rest of the tab's visit, so a reload returns to the model.
// The keys carry the launch's number, like the storage the page reads (the boot's
// «acs_guest_project_v2»): a browser that used a version before the launch starts as a
// new visitor's, on this page first.
const INTRO_KEY = 'acs_intro_seen_v3';
const INTRO_LEFT = 'acs_intro_left_v2';
const PROJECT_HINT = 'acs_guest_has_project_v2';
const stored = key => { try { return localStorage.getItem(key); } catch { return null; } };
const store = (key, value) => { try { localStorage.setItem(key, value); } catch {} };
const leftThisVisit = () => { try { return sessionStorage.getItem(INTRO_LEFT) === '1'; } catch { return false; } };
const leave = () => { store(INTRO_KEY, '1'); try { sessionStorage.setItem(INTRO_LEFT, '1'); } catch {} window.ACS_LANDING?.forget?.(); };
// The open card: {project()} turns «تجوّل في الفيلا التجريبية» into «متابعة مشروعي» when the
// visitor's own project is restored behind it.
let intro = null;
// Opens the description to write in, and takes the first page's words there (set up with the page's own panels).
let writeBrief = null, takeWords = null;
function hasProject(yes) {
  // A draft of before the launch, opened from the list, says nothing about the launch's page.
  if (window.ACS_AUTH.savedBeforeLaunch) return;
  store(PROJECT_HINT, yes ? '1' : '0');
  if (yes) intro?.project();
}
function showIntro() {
  // The card is extra: whatever fails in it, the workspace still opens.
  try { introCard(); } catch {}
}
function introCard() {
  // FM-5 (final QA 2026-12-08): the landing is written in index.html and drawn with the
  // page's first paint (boot/landing.js, app.css). Its buttons worked from boot/landing.js
  // until now; from here this file runs it, as it did when it made the card itself.
  const card = $('guestIntro');
  const early = window.ACS_LANDING;
  early?.adopt?.();
  const shown = on => document.documentElement.classList.toggle('acs-landing', on);
  // Left before the studio opened: what the visitor chose there is done now.
  if (early?.pending) {
    card?.remove(); shown(false);
    const { words, pending } = early;
    if (words) setTimeout(() => takeWords?.(words, pending === 'try', pending !== 'sample'));
    else if (early.pending === 'try') setTimeout(() => { if (writeBrief) writeBrief(); else $('descText')?.focus(); });
    if (early.pending === 'sample') walkTheExample(() => stored(PROJECT_HINT) !== '1');
    return;
  }
  // A visitor lands on «/»; our own links (?guest=1, examples, projects) do not
  // need it. «intro=1» shows it on any of them, for a preview.
  const query = new URLSearchParams(location.search);
  const preview = query.get('intro') === '1';
  const away = !preview && ((early?.hasRoute ?? [...query.keys()].length) || leftThisVisit() || (stored(INTRO_KEY) && stored(PROJECT_HINT) !== '0'));
  if (!card || away) { card?.remove(); shown(false); return; }
  shown(true);
  const brief = card.querySelector('#guestIntroBrief');
  const begun = () => { if (brief.value.trim()) journey('brief_started', { surface: 'visitor' }); };
  begun();   // written before the studio opened
  brief.addEventListener('input', () => { early?.say?.(''); begun(); });
  // Closed from inside the card (✕, the second button, Escape), focus goes on to
  // the project bar's first action instead of falling back to the top of the page.
  // Whichever way it closes, what he wrote in it goes to the description's box.
  const close = (fromCard = false, asked = '') => {
    const words = brief.value.trim();
    const refocus = fromCard && card.contains(document.activeElement);
    card.remove(); document.removeEventListener('pointerdown', outside, true);
    shown(false);
    intro = null;
    leave();
    if (words) takeWords?.(words, asked === 'try', asked !== 'sample');
    if (refocus) $('guestStart')?.focus();
    return words;
  };
  // Touching the model or any control means the visitor has begun: the card goes.
  const outside = e => { if (!card.contains(e.target)) close(); };
  document.addEventListener('pointerdown', outside, true);
  card.querySelector('#guestIntroClose').addEventListener('click', () => close(true));
  // Launch test 2026-12-02: the second button only closed the card. It starts the
  // walk at the example's entrance (as soon as the example is drawn). With the
  // visitor's own project behind the card, the same button only opens the project.
  const second = card.querySelector('#guestIntroSample');
  let own = false;
  second.addEventListener('click', () => { close(true, 'sample'); if (!own) walkTheExample(); });
  intro = { project() { own = true; second.textContent = 'متابعة مشروعي'; } };
  // Round 4, G: the way in without an account. What he wrote is drawn, after the same questions
  // as in the studio; with nothing written, the description field takes the focus, as
  // «اكتب وصف مبناك» does.
  card.querySelector('#guestIntroTry').addEventListener('click', () => {
    if (close(false, 'try')) return;
    if (writeBrief) writeBrief(); else $('descText')?.focus();
  });
  card.addEventListener('keydown', e => {
    if (e.key === 'Escape') return close(true);
  });
  // Final audit 2026-12-11 (A-1): at 820 px or less the card covers the page, so a Tab past
  // its last control reached buttons under it that nobody could see. Focus that leaves the
  // card there closes it, as a touch outside it does.
  card.addEventListener('focusout', e => {
    if (e.relatedTarget && !card.contains(e.relatedTarget) && matchMedia('(max-width: 820px)').matches) close();
  });
  // Keep the same visual and accessible toggle before and after studio startup.
  const gallery = card.querySelector('.guest-intro-gallery'), swap = card.querySelector('#guestIntroSwap');
  swap.addEventListener('click', () => early.swap(card, swap));
  // A picture that does not arrive leaves the words and the two actions, not a hole
  // (one that failed before now was caught by boot/landing.js).
  for (const image of gallery.querySelectorAll('img')) {
    image.addEventListener('error', () => { gallery.hidden = true; });
    if (image.complete && image.currentSrc && !image.naturalWidth) gallery.hidden = true;
  }
  // Review 2026-11-30 (#28): appended last, its first action was the 49th Tab stop
  // on a desktop and the 11th on a phone. The card is fixed in place, so where it
  // sits in the page sets only the order: index.html writes it right after the skip
  // links, the first thing the keyboard reaches. It opens by itself, so it takes no focus.
}
// Once the visitor's own project is back, or known not to come (a device store that never answers
// does not hold his words for ever).
function whenRestored(run) {
  const banner = $('acsGuestBanner');
  if (!banner || banner.dataset.recovery === 'complete') { run(); return; }
  let timer;
  const observer = new MutationObserver(() => { if (banner.dataset.recovery === 'complete') go(); });
  const go = () => { observer.disconnect(); clearTimeout(timer); run(); };
  observer.observe(banner, { attributes: true, attributeFilter: ['data-recovery'] });
  timer = setTimeout(go, 15000);
}
// still: asked before the studio opened (boot/landing.js), the walk waits for the example
// to be drawn and is taken only if the visitor's own project is not what came back.
function walkTheExample(still = () => true) {
  const banner = $('acsGuestBanner');
  if (!banner || banner.dataset.recovery === 'complete') { if (still()) A.startWalk?.(); return; }
  const observer = new MutationObserver(() => {
    if (banner.dataset.recovery !== 'complete') return;
    observer.disconnect();
    if (still()) A.startWalk?.();
  });
  observer.observe(banner, { attributes: true, attributeFilter: ['data-recovery'] });
  setTimeout(() => observer.disconnect(), 60000);
}
function A_AUTH_SCOPE() { return window.ACS_AUTH.storageScope(); }
// Where Apple's AR Quick Look opens a rel="ar" link: Safari (or another WebKit browser) on an
// iPhone or iPad, which says so itself; an iPad that asks for the desktop site reports a Mac
// with a touch screen. The same test as approved-viewer.mjs, held to iOS as <model-viewer> is.
// engine-guard.js decides the same for its fallback link.
function appleQuickLook() {
  try {
    const nav = globalThis.navigator || {};
    const ios = /iPad|iPhone|iPod/.test(nav.userAgent || '') || (nav.platform === 'MacIntel' && nav.maxTouchPoints > 1);
    return ios && Boolean(document.createElement('a').relList?.supports?.('ar'));
  } catch { return false; }
}
// A studio already loaded on the account's page (a local test host) opens for the member later.
A.openGuestWorkspace = openGuestWorkspace;
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', openGuestWorkspace);
else openGuestWorkspace();
