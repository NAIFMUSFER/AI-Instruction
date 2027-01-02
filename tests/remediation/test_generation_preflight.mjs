// An early, honest refusal before the paid confirmation (live QA): a 20 × 25 m
// plot with six flats assumed 9 stalls (1.5 per flat) where about 6 fit in the
// front setback. The server refused the request after the owner had confirmed the
// paid dialog, and the page called that refusal a lost confirmation to recover.
// Here: the client preflight gives the server's verdict on the same request, before
// the dialog; a 4xx refusal releases the request and keeps the inputs; only a real
// loss after sending keeps the recovery flow; the dialog states the call ceiling sent.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
// Audit TC-06: the refusal test is imported from its module, as the page imports it.
import {forgetJob, refusedByServer, transientPoll} from '../../public/app/ui/design-status.mjs';
import {notDoneRows} from '../../public/app/ui/not-done.mjs';
import {trialClosed} from '../../public/app/generated/building-words.mjs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import vm from 'node:vm';
import {plotPreflight, preview, summaryText} from '../../public/app/core/plot-rules.mjs';
import {typedLines} from '../../public/app/core/typed-lines.mjs';
import {boxClashes, designDoubt, designHeld, quickDoubts, startReading, typedNote} from '../../public/app/ui/design-start.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
let passed = 0;
const check = async (name, fn) => { await fn(); passed++; console.log('PASS', name); };
const python = (code, input) => {
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');' + code],
    {input: JSON.stringify(input), encoding: 'utf8', cwd: ROOT});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
};
const rows = ({w = 20, d = 25, levels = 3, units = 6, bw, bd} = {}) => [
  {metric: 'site_width_m', expected: w}, {metric: 'site_depth_m', expected: d}, {metric: 'level_count', expected: levels},
  ...(units != null ? [{metric: 'unit_count', expected: units}] : []),
  ...(bw != null ? [{metric: 'building_width_m', expected: bw}, {metric: 'building_depth_m', expected: bd}] : [])];
const plot = (extra = {}) => ({streets: [], setbacks_m: {}, parking: {placement: 'front_setback'}, landing_entries: false, ...extra});
const LIVE = {brief: 'عمارة سكنية من ٣ أدوار على أرض ٢٠×٢٥ متر، في كل دور شقتان، مع درج مركزي وحوش خلفي\n\nنوع المشروع: سكني / عمارة / فيلا',
  requirements: rows(), plot: plot()};

await check('the client preflight gives the server verdict on the same request', () => {
  const ground = use => ({levels: [{name: 'الدور الأرضي', use, units: []}, {name: 'الأول', use: 'residential', units: [{name: 'أ'}]}]});
  const cases = [
    LIVE,
    {...LIVE, plot: plot({parking: {placement: 'front_setback', count: 6}})},
    {...LIVE, plot: plot({parking: {placement: 'front_setback', count: 7}})},
    {...LIVE, requirements: rows({units: 4}), plot: plot({parking: {placement: 'pilotis'}})},
    {...LIVE, plot: plot({parking: {placement: 'none'}})},
    {...LIVE, requirements: rows({units: null})},
    {...LIVE, plot: plot({setbacks_m: {N: 12, S: 12}})},
    {...LIVE, requirements: rows({bw: 18, bd: 20})},
    {...LIVE, requirements: rows({levels: 1, units: 4}), plot: plot({parking: {placement: 'pilotis'}})},
    {...LIVE, requirements: rows({w: 12, d: 20, units: 8}), plot: plot({parking: {placement: 'pilotis'}})},
    {...LIVE, plot: plot({streets: ['E']}), requirements: rows({d: 30})},
    // A confirmed program card fills what the plot block leaves empty, as on the server.
    {...LIVE, requirements: rows({d: 30}), program: {site: {street_sides: ['E']}}},
    {...LIVE, program: {parking: {count: 6, stall_width_m: 2.7, stall_depth_m: 5.2}}},
    {...LIVE, program: {parking: {count: 6}}},
    {...LIVE, requirements: rows({units: 4}), program: ground('parking')},
    {...LIVE, requirements: rows({w: 12, d: 20, units: 8}), program: ground('parking')},
    {...LIVE, plot: plot({parking: {placement: 'pilotis'}}), program: {site: {footprint: {width_m: 14, depth_m: 16, position: null}}}},
    {...LIVE, requirements: rows({units: 9}), plot: plot({parking: {placement: 'pilotis'}})},
    // One villa: one stall up to 400 m² of land, two above.
    {brief: 'أبغى فيلا عائلية في جدة', requirements: rows({w: 15, d: 20, levels: 2, units: null}), plot: plot()},
    {brief: 'أبغى فيلا عائلية في جدة', requirements: rows({w: 6, d: 30, levels: 2, units: null}), plot: plot()},
    {...LIVE, requirements: rows({w: 0})},
  ];
  const server = python(`
import acs_plot_rules as P
from acs_plan_review import PlanError
out=[]
for c in json.load(sys.stdin):
    try:
        P.resolve(c['plot'], c['brief'], c['requirements'], None, program=c.get('program'), brief_words=True)
        out.append(None)
    except PlanError as e:
        out.append(e.code)
print(json.dumps(out))`, cases);
  const client = cases.map(c => plotPreflight(c)?.code ?? null);
  assert.deepEqual(client, server);
  assert.ok(server.filter(Boolean).length >= 8 && server.filter(c => c === null).length >= 7, JSON.stringify(server));
  assert.equal(server[0], 'PLOT_PARKING_DOES_NOT_FIT', 'the live request');
});

await check('the live refusal says what is short and the one choice to make, in two plain Arabic sentences', () => {
  // Owner QA 2026-11-29 (R-3): a ~90-word paragraph in the status line that named
  // «الخطوة 01» while the steps read ١ to ٤.
  const {message, reason} = plotPreflight(LIVE);
  // Final audit FA-4: the ways out include a lower count, the regulatory default being an assumption.
  assert.equal(reason, 'المواقف المطلوبة 9 (1.5 لكل شقة × 6 شقق) ولا يتسع الارتداد الأمامي إلا لـ6. قلّل «عدد المواقف» إلى 6، أو اختر في «مكان المواقف» «تحت المبنى» أو «في قبو».');
  assert.equal(reason.split(/[.؟!]\s/).length, 2, 'two sentences');
  assert.ok(reason.split(/\s+/).length <= 30, reason.split(/\s+/).length + ' words');
  for (const part of [reason, 'لم يُرسل أي طلب إلى الذكاء الاصطناعي', 'الخطوة 1'])
    assert.ok(message.includes(part), part + ' in ' + message);
  assert.ok(!message.includes('01') && !/[A-Z]{3,}/.test(message), 'no «01», no raw code');
  // Step 01 shows the requirement against the capacity whether it fits or not.
  const fits = preview({levels: 3, units: 4, width: 20, depth: 25, placement: 'pilotis'});
  assert.match(summaryText(fits, 'pilotis'), /المواقف المطلوبة 6 \(افتراض نظامي: 1\.5 موقف لكل شقة × 4 شقق مقربة للأعلى\)؛ السعة التقديرية 11 في الدور الأرضي\./);
  const typed = preview({levels: 3, units: 6, width: 20, depth: 25, count: 8});
  assert.equal(typed.warnings.find(w => w.includes('لا يتسع')), 'عدد المواقف الذي أدخلته 8 ولا يتسع الارتداد الأمامي إلا لـ6. قلّل «عدد المواقف» إلى 6، أو اختر في «مكان المواقف» «تحت المبنى» أو «في قبو».');
  // The summary keeps the numbers; the sentence is said once, in the alert (FA-4).
  assert.match(summaryText(typed, 'front_setback'), /المواقف المطلوبة 8 \(من إدخالك\)؛ السعة التقديرية 6 في الارتداد الأمامي، أقل من المطلوب\.$/);
  // Pilotis: the flats or the count lower, or a basement; nothing to lower when nothing fits.
  const under = preview({levels: 3, units: 12, width: 20, depth: 25, placement: 'pilotis'});
  assert.match(under.warnings.find(w => w.includes('لا يتسع')), /^المواقف المطلوبة 18 \(1\.5 لكل شقة × 12 شقة\) ولا يتسع الدور الأرضي تحت المبنى إلا لـ(\d+)\. قلّل «عدد المواقف» إلى \1 أو عدد الشقق، أو اختر في «مكان المواقف» «في قبو»\.$/);
  const none = preview({levels: 3, units: 6, width: 6, depth: 25, streets: ['N'], setbacks: {W: 0, E: 0}, placement: 'front_setback'});
  assert.equal(none.warnings.find(w => w.includes('لا يتسع')), 'المواقف المطلوبة 9 (1.5 لكل شقة × 6 شقق) ولا يتسع الارتداد الأمامي إلا لـ0. اختر في «مكان المواقف» «تحت المبنى» أو «في قبو».');
  // A corner plot: the stalls are counted on the primary street alone (as the server does), and it says so.
  const corner = preview({levels: 3, units: 6, width: 20, depth: 25, streets: ['N', 'E']});
  assert.equal(corner.capacity, preview({levels: 3, units: 6, width: 20, depth: 25, streets: ['N']}).capacity);
  assert.ok(corner.warnings.find(w => w.includes('لا يتسع')).endsWith(' تُحسب المواقف على واجهة الشارع الرئيسي وحدها.'));
});

// ── the shipped generate handler, run on stubs ──────────────────────────────
const source = readFileSync(new URL('../../public/app/ui/connected-workspace.mjs', import.meta.url), 'utf8');
const start = source.indexOf('function generationCalls(program,requirements){');
// Stop before the unrelated studio and file viewers are installed.
const end = source.indexOf('function syncDesignerHint(', start);
assert.ok(end > start, 'generate handler boundary found');
const handler = source.slice(start, end);
assert.ok(start > 0 && handler.includes('async function generation('), 'generate handler found');
// The shipped reference helper (audit BE-03) runs in the same sandbox.
const reference = source.match(/^const withReference=.*$/m);
assert.ok(reference, 'the reference helper is found');
assert.match(source, /if\(!session\)throw Object\.assign\(new Error\('انتهت جلسة الدخول[^']*'\),\{code:'AUTH_REQUIRED',status:401\}\)/,
  'a missing session fails before sending, as a refusal');

function setup({request = LIVE, clashes = [], answer, budget = '12', reading = {}, running = null, chosen = null, upload = null, yes = true, type = 'residential', off = {}} = {}) {
  const nodes = new Map(), storage = new Map(), t = {confirms: [], requests: [], statuses: [], steps: [], shown: 0, handled: [], refreshed: 0, polls: []};
  const $ = id => { if (!nodes.has(id)) nodes.set(id, {id, hidden: true, checked: true, value: id === 'cwBudget' ? budget : id === 'cwType' ? type : ''}); return nodes.get(id); };
  const context = vm.createContext({
    $, root: {querySelector: () => null}, state: {head: 'R1'}, pendingJob: null, pollTimer: null, refusedByServer, transientPoll, schedulePoll: delay => t.polls.push(delay),
    crypto: {randomUUID: () => 'J1'}, jobKey: () => 'job', forgetJob,
    // Audit FA-10: the page removes the stored job only when it is this tab's own, so the
    // fake reads it back as the page writes it ({jobId,…}); the map keeps the bare id.
    localStorage: {getItem: k => storage.has(k) ? JSON.stringify({jobId: storage.get(k)}) : null,
      setItem: (k, v) => storage.set(k, v), removeItem: k => storage.delete(k)},
    // The boxes against the words (typed-lines.mjs); the land's comparison is the server's answer.
    typedLines, quickDoubts, typedNote, landClashes: async () => clashes, briefEditor: {boxes: () => ({}), linked: () => false},
    planUpload: {isRead: () => !!upload, command: () => ({...upload}), calls: () => upload ? 2 : null, confirm: () => null},
    // Audit G-02: the type the owner chose above the brief (a chip or an answer) is sent with the request.
    // FB-01 re-review: an uploaded plan with none is asked for one (building-type.mjs forUpload).
    typePick: {chosen: () => chosen, forUpload: () => { t.askedType = (t.askedType || 0) + 1; return trialClosed.upload_type_ar; }},
    plotRules: {boxes: () => ({plot: request.plot}), command: () => type === 'residential' ? {plot: request.plot} : {}, preflight: r => r.plot ? plotPreflight(r) : null, show: () => { t.shown++; }},
    residentialOptions: {program: base => base, boxes: () => off}, briefProgram: () => ({brief: request.brief, requirements: request.requirements}),
    briefReader: {command: () => reading},
    confirmPaid: async (text, go, title, held) => { t.confirms.push(text); t.held = held; return Array.isArray(yes) ? yes.shift() : yes; }, notDoneRows,
    beginJob: id => { context.pendingJob = id; storage.set('job', id); $('cwJobProgress').hidden = false; },
    stopProgress: () => { $('cwJobProgress').hidden = true; }, progressPhase() {}, setBusy() {}, clearTimeout() {},
    status: (text, bad) => t.statuses.push([!!bad, text]), step: n => t.steps.push(n),
    ownerMessage: (code, message, fallback) => typeof message === 'string' && /[؀-ۿ]/.test(message) ? message : fallback,
    // ``answer``: what the server says each time, or a list, one a request.
    api: async body => { t.requests.push(structuredClone(body)); const said = Array.isArray(answer) ? answer.shift() : answer; if (said instanceof Error) throw said; return said; },
    handleJob: async job => { t.handled.push(job); },
    // Audit UXD-02: a start refused for a running job reads the project again and
    // follows that job when the state names one (``running``), as «تحديث» does.
    dropSharedState() {}, refresh: async () => { t.refreshed++; if (running) context.state = {head: 'R1', running_job: running, ...(running.kind === 'read_brief' ? {reading_facts: true} : {})}; },
    followRunning: () => { if (!context.state?.running_job || context.state.reading_facts) return false; context.pendingJob = context.state.running_job.id; storage.set('job', context.pendingJob); return true; },
    schedulePoll: delay => t.polls.push(delay),
  });
  vm.runInContext(reference[0], context);
  vm.runInContext(handler, context);
  return {t, context, storage, $};
}
const failure = (status, code, message) => Object.assign(new Error(message), {status, code});
const FITS = {...LIVE, plot: plot({parking: {placement: 'front_setback', count: 6}})};

await check('a refusal the client can see stops before the paid dialog, with nothing pending', async () => {
  const {t, context, storage} = setup();
  await assert.rejects(context.generation('A'), e => e.message.includes('ولا يتسع الارتداد الأمامي') && e.message.includes('لم يُرسل أي طلب'));
  assert.equal(t.confirms.length, 0, 'the paid dialog never opens');
  assert.equal(t.requests.length, 0, 'nothing is sent');
  assert.equal(context.pendingJob, null); assert.equal(storage.has('job'), false, 'no pending job id is stored');
  assert.deepEqual(t.steps, [1], 'back to step 01'); assert.equal(t.shown, 1, 'the plot inputs are opened');
});

// Second check (26 Dec 2026): a box that says otherwise than the words stopped the quick generation, a
// false contradiction included. It is asked about in the confirmation, as a full design's is, and his
// yes goes with the start (the server refuses one he was not shown).
await check('a box that says otherwise than the description is asked about in the confirmation, and never stops the quick generation', async () => {
  const request = {request: FITS, answer: {job: {id: 'J1', status: 'queued'}}, clashes: [{box: 'coverage', label: 'نسبة البناء', said: '50%', typed: '70%'}]};
  const said = 'تعارض بين الوصف والحقول في نسبة البناء: الوصف يذكر 50% والحقل 70%.';
  const {t, context} = setup(request);
  await context.generation('A');
  assert.equal(t.confirms.length, 1); assert.deepEqual([...t.held.doubts], [said]);
  assert.match(t.held.next, /يأخذ التوليد السريع بما في الخانات/); assert.equal(t.held.start, 'ابدأ بما في الخانات');
  assert.equal(t.requests.length, 1); assert.deepEqual([...t.requests[0].as_written], [said + ' صحّح أحدهما قبل البدء.']);
  const no = setup({...request, yes: false});
  await no.context.generation('A');
  assert.equal(no.t.requests.length, 0, 'nothing is sent without his yes'); assert.equal(no.storage.has('job'), false);
  const none = setup({request: FITS, answer: {job: {id: 'J1', status: 'queued'}}});
  await none.context.generation('A');
  assert.equal(none.t.held, null); assert.equal('as_written' in none.t.requests[0], false, 'nothing doubted, nothing said');
});

// Release B's checker (28 Dec 2026): the free listing had not answered, or the land came with an uploaded plan, so a
// difference the server alone found was refused after his yes. It is asked once, and his yes starts it.
await check('a difference only the server found is asked once more, and his yes starts it', async () => {
  const text = 'تعارض بين الوصف والحقول في أبعاد الأرض: الوصف يذكر «أرض 20 × 30» والحقول عرض الأرض 20 م وعمق الأرض 25 م. صحّح أحدهما قبل البدء.';
  const conflict = () => failure(400, 'BRIEF_FIELDS_CONFLICT', text), job = {job: {id: 'J1', status: 'queued'}};
  const {t, context} = setup({request: FITS, answer: [conflict(), job]});
  await context.generation('A');
  assert.equal(t.confirms.length, 2); assert.equal(t.requests.length, 2); assert.equal(t.handled.length, 1, 'it started');
  assert.deepEqual([...t.held.doubts], [text.replace(' صحّح أحدهما قبل البدء.', '')], 'the question alone, no order');
  assert.deepEqual(['as_written' in t.requests[0], [...t.requests[1].as_written]], [false, [text]]);
  const no = setup({request: FITS, answer: [conflict(), job], yes: [true, false]});
  await no.context.generation('A');
  assert.equal(no.t.requests.length, 1, 'nothing is sent again without his yes');
  assert.equal(no.context.pendingJob, null); assert.equal(no.storage.has('job'), false, 'and no job is left to recover');
  const same = setup({request: FITS, answer: [conflict(), conflict(), job]});
  await same.context.generation('A');
  assert.equal(same.t.requests.length, 2, 'the same sentence is never asked twice'); assert.equal(same.t.statuses.at(-1)[0], true);
  const wall = setup({request: FITS, answer: [failure(400, 'PLOT_ENVELOPE_TOO_SMALL', 'المساحة لا تكفي.'), job]});
  await wall.context.generation('A');
  assert.equal(wall.t.confirms.length, 1, 'a refusal that is no question stays a refusal');
});

// The checker's second look (28 Dec 2026): the full design was still refused after his yes in the same case.
const design = source.slice(source.indexOf('async function designFull(){'), source.indexOf('\n}\n', source.indexOf('async function designFull(){')) + 3);
await check('a full design is asked once more too, and his yes starts it', async () => {
  assert.ok(design.includes("action:'design'"), 'the design start is found');
  const text = 'تعارض بين الوصف والحقول في أبعاد الأرض: الوصف يذكر «أرض 20 × 30» والحقول عرض الأرض 20 م وعمق الأرض 25 م. صحّح أحدهما قبل البدء.';
  const conflict = () => failure(400, 'BRIEF_FIELDS_CONFLICT', text), job = {job: {id: 'J1', status: 'queued'}};
  const run = async (answer, yes = true) => {
    const s = setup({request: FITS, answer, yes});
    let ids = 0;
    s.$('cwBrief').value = 'فيلا دورين على أرض 20 × 30';
    Object.assign(s.context, {projectId: 'P1', revisionEpoch: 1, designBoxes: () => ({}), typedBoxes: async () => ({clashes: [], left: [], lines: [], same: []}),
      sentBrief: (stated, words) => words, briefLength: t => t.length, designerBriefMax: () => 24000, trialUsedUp: () => '', designHeld, designDoubt, boxClashes, startReading,
      designConfirmation: () => 'تصميم كامل', designTerms: () => '', BRIEF_TO_PROVIDER: '', PLAN_TO_PROVIDER: '', PLAN_BRIEF: '', revealProgress() {}, transientPoll: () => false,
      BRIEF_KEPT_HERE: 'وصفك محفوظ في هذا المتصفح فقط.', keptHere: () => '.', crypto: {randomUUID: () => 'J' + ++ids},
      state: {head: null, designer_remaining: 1}, root: {classList: {contains: () => true}, querySelector: () => null}});
    s.context.briefEditor.doubts = () => []; s.context.briefEditor.stated = () => ({requirements: [], left: []});
    Object.assign(s.context.typePick, {forDesigner: t => t, ask: () => false, line: () => ''});
    s.context.planUpload.command = () => ({});
    // the free listing answers with nothing (an older server), and the start with ``answer``
    const start = s.context.api; s.context.api = async body => { if (body.action === 'design_rows') throw failure(400, 'WORKSPACE_ACTION_INVALID', 'x'); return start(body); };
    vm.runInContext(design, s.context);
    await s.context.designFull();
    return s;
  };
  const {t} = await run([conflict(), job]);
  assert.equal(t.confirms.length, 2); assert.equal(t.requests.length, 2); assert.equal(t.handled.length, 1, 'it started');
  assert.deepEqual([...t.held.doubts], [text.replace(' صحّح أحدهما قبل البدء.', '')]);
  assert.deepEqual([[...t.requests[0].as_written || []], [...t.requests[1].as_written]], [[], [text]]);
  assert.notEqual(t.requests[0].job_id, t.requests[1].job_id);
  const no = await run([conflict(), job], [true, false]);
  assert.equal(no.t.requests.length, 1, 'nothing is sent again without his yes'); assert.equal(no.context.pendingJob, null);
  assert.match(no.t.statuses.at(-1)[1], /^لم يبدأ التصميم/);
  const same = await run([conflict(), conflict(), job]);
  assert.equal(same.t.requests.length, 2, 'the same sentence is never asked twice');
  const other = await run([failure(400, 'DESIGNER_PROVIDER_CREDIT', 'متوقف مؤقتًا.'), job]);
  assert.equal(other.t.confirms.length, 1, 'a refusal that is no question stays a refusal');
});

// Second check (26 Dec 2026): 50% typed for the land, then «مستودع» pressed, and the box was dropped in silence.
await check('the boxes off the page are told before a quick generation, and those of the land go with a warehouse', async () => {
  const job = {answer: {job: {id: 'J1', status: 'queued'}}}, off = {home: {city: ''}, homes: [{units: '8', unitsScope: 'total'}]};
  const STORE = {brief: 'مستودع على أرض 60 × 80 م مع مكتب صغير.', requirements: rows({w: 60, d: 80, levels: 1, units: null}),
    plot: {streets: ['N'], street_width_m: 40, setbacks_m: {N: 10}, max_coverage: 0.5, parking: {placement: 'front_setback', count: 8}}};
  const LINES = 'شارع من الشمال بعرض 40 م.\nارتداد 10 م من الشمال.\nنسبة البناء لا تزيد على 50% من مساحة الأرض.\n8 مواقف سيارات.';
  const {t, context} = setup({...job, request: STORE, type: 'warehouse', off});
  await context.generation('A');
  const [sent] = t.requests;
  assert.equal(sent.brief, STORE.brief + '\n' + LINES); assert.equal(sent.plot, undefined); assert.equal('as_written' in sent, false);
  assert.deepEqual([...t.held.doubts], []);
  for (const said of [...LINES.split('\n'), '8 شقق في المبنى كله', 'لا تخص نوع مبناك']) assert.ok(t.held.more.includes(said), said + ' in ' + t.held.more);
  // The quick reading of his own plan takes none of them, and says so.
  const upload = {source_id: 'S1', source_mode: 'preserve', source_read: {scale: {kind: 'written'}, north: 'up'}};
  const read = setup({...job, request: STORE, type: 'warehouse', off, chosen: 'warehouse', upload});
  await read.context.generation('A');
  assert.equal(read.t.requests[0].brief, STORE.brief);
  assert.match(read.t.held.more, /^لا تدخل خانات الأرض والغرف مع مخططك المرفوع، فلم نأخذ منها: .*50%.*8 شقق/);
});

await check('a server refusal (4xx with its code) shows its Arabic reason, keeps the inputs and leaves no job to recover', async () => {
  const reason = 'المساحة القابلة للبناء 280 م² في الدور لا تكفي 2 شقق بنحو 130 م² للشقة مع الدرج. قلّل الشقق في الدور أو عدد الغرف، أو راجع الارتدادات ونسبة البناء.';
  for (const [answer, plotStep] of [[failure(400, 'PLOT_ENVELOPE_TOO_SMALL', reason), true],
    [failure(409, 'GENERATION_IN_PROGRESS', 'توجد مهمة توليد أو تعديل جارية لهذا المشروع. تابعها حتى تنتهي ثم افتح آخر نسخة؛ لم يُرسل أي طلب إلى الذكاء الاصطناعي.'), false],
    [failure(429, 'ACS_RATE_LIMITED', 'تجاوزت حد التوليد. حاول لاحقًا.'), false],
    [failure(401, 'AUTH_REQUIRED', 'انتهت جلسة الدخول. أعد تحميل الصفحة لتسجيل الدخول؛ نسخك محفوظة.'), false]]) {
    const {t, context, storage, $} = setup({request: FITS, answer});
    await context.generation('A');
    assert.equal(t.confirms.length, 1); assert.equal(t.requests.length, 1, 'sent once, never resent');
    const [bad, text] = t.statuses.at(-1);
    // Audit AR-03: a reason that already says nothing was sent is not followed by the same sentence again.
    const already = /لم يُرسل|لم يبدأ/.test(answer.message);
    assert.ok(bad && text.startsWith(answer.message) && (already
      ? !text.includes('لم يبدأ التوليد') && text.match(/لم يُرسل/g).length === 1
      : text.includes('لم يبدأ التوليد') && text.includes('مدخلاتك كما هي')), text);
    assert.ok(!/لم يصل تأكيد|متابعة المهمة|استعد/.test(text), 'no lost-confirmation or recovery wording: ' + text);
    assert.equal(context.pendingJob, null, answer.code); assert.equal(storage.has('job'), false, 'the pending job id is released: ' + answer.code);
    assert.equal($('cwRecoverJob').hidden, true); assert.equal($('cwJobProgress').hidden, true);
    assert.deepEqual(t.steps, plotStep ? [1] : [], answer.code);
    assert.equal(t.handled.length, 0);
  }
});

await check('a type the owner chose is sent with the request, and none is sent when not chosen', async () => {
  for (const chosen of ['mosque', null]) {
    const {t, context} = setup({request: FITS, answer: {job: {id: 'J1', status: 'queued'}}, chosen});
    await context.generation('A');
    assert.equal(t.requests.length, 1);
    assert.equal(t.requests[0].building_type, chosen || undefined, String(chosen));
  }
});

await check('an uploaded plan is read only with the type the owner chose, asked for in step 01 before anything is paid (FB-01)', async () => {
  const upload = {source_id: 'S1', source_mode: 'preserve', source_read: {scale: {kind: 'written'}, north: 'up'}};
  const VILLA = {brief: 'قراءة مخطط فيلا من ملفي', requirements: rows({w: 15, d: 20, levels: 2, units: null})};
  const none = setup({request: VILLA, answer: {job: {id: 'J1', status: 'queued'}}, upload});
  await assert.rejects(none.context.generation('A'), e => e.message === trialClosed.upload_type_ar);
  assert.equal(none.t.askedType, 1, 'the chips are offered');
  assert.deepEqual(none.t.steps, [1], 'back to step 01, where the chips are');
  assert.equal(none.t.confirms.length + none.t.requests.length, 0, 'no paid dialog and nothing sent');
  assert.equal(none.context.pendingJob, null);
  const villa = setup({request: VILLA, answer: {job: {id: 'J1', status: 'queued'}}, upload, chosen: 'villa'});
  await villa.context.generation('A');
  assert.equal(villa.t.askedType, undefined);
  assert.equal(villa.t.requests.length, 1);
  assert.deepEqual([villa.t.requests[0].source_id, villa.t.requests[0].building_type], ['S1', 'villa'], 'sent with the read');
});

await check('a refused chat edit is released the same way', async () => {
  assert.ok(source.includes("catch(err){if(refusedByServer(err)){await refusedGeneration(err,'التعديل');return;}throw err;}"), 'the chat edit tells a refusal from a loss');
  const {t, context, storage} = setup();
  context.pendingJob = 'J2'; storage.set('job', 'J2');
  await context.refusedGeneration(failure(409, 'STALE_REVISION', 'افتح آخر نسخة قبل التوليد.'), 'التعديل');
  assert.equal(context.pendingJob, null); assert.equal(storage.has('job'), false);
  assert.equal(t.statuses.at(-1)[1], 'افتح آخر نسخة قبل التوليد. لم يبدأ التعديل، ولم يُرسل أي طلب إلى الذكاء الاصطناعي، ومدخلاتك كما هي.');
});

await check('a refused designer start says nothing ran and nothing was counted', async () => {
  // Live 2026-11-28: the AI credit was at zero; the provider refused the session.
  // The server's message says it is on ACS's side; the tail must not claim that no
  // request reached the AI, only what is true for the owner.
  // Final audit FV-4: «ووصفك محفوظ كما هو» read as saved to the account, and a new session
  // showed an empty description. Before a design starts it is kept in this browser only.
  // #468: a design may start from an uploaded plan with no description. The line about
  // where the description is kept is said only when there is one.
  assert.ok(source.includes("refusedGeneration(e,'التصميم',read?' لم يبدأ التصميم ولم يُحتسب عليك.':' لم يبدأ التصميم ولم يُحتسب عليك شيء'+keptHere(brief))"), 'the designer start has its own outcome');
  assert.ok(source.includes("const keptHere=brief=>brief?'، و'+BRIEF_KEPT_HERE:'.';"), 'the description line is said only when there is a description');
  assert.ok(source.includes("const BRIEF_KEPT_HERE='وصفك محفوظ في هذا المتصفح فقط، ولا يُحفظ في حسابك قبل أن يبدأ التصميم.';"));
  assert.ok(source.includes("status('لم يبدأ التصميم. '+(uploaded?'مخططك المرفوع محفوظ في مشروعك'+keptHere(brief):BRIEF_KEPT_HERE))"), '«ليس الآن» says where the description is kept');
  assert.ok(!/وصفك محفوظ كما هو|ووصفك محفوظان كما هما/.test(source), 'no line claims the description is saved as is');
  const {t, context} = setup();
  const message = 'التصميم الكامل متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا.';
  await context.refusedGeneration(failure(400, 'DESIGNER_PROVIDER_CREDIT', message), 'التصميم', ' لم يبدأ التصميم ولم يُحتسب عليك شيء، ووصفك محفوظ في هذا المتصفح فقط، ولا يُحفظ في حسابك قبل أن يبدأ التصميم.');
  assert.equal(t.statuses.at(-1)[1], message + ' لم يبدأ التصميم ولم يُحتسب عليك شيء، ووصفك محفوظ في هذا المتصفح فقط، ولا يُحفظ في حسابك قبل أن يبدأ التصميم.');
  assert.equal(t.refreshed, 0, 'a refusal for another reason reads nothing again');
});

// «فهمنا من وصفك»: he stopped waiting for the reading and pressed another start before it ended. There is
// nothing on the page to follow, so he is told what runs and what to do.
await check('a start refused because his description is still being read says so', async () => {
  const {t, context} = setup({request: FITS, answer: failure(409, 'GENERATION_IN_PROGRESS', 'توجد مهمة جارية لهذا المشروع. تابعها حتى تنتهي.'), running: {id: 'R9', kind: 'read_brief', design: false}});
  await context.generation('A');
  assert.equal(t.requests.length, 1); assert.equal(context.pendingJob, null, 'nothing is left pending');
  assert.equal(t.statuses.at(-1)[1], 'ما زلنا نقرأ وصفك من ضغطة سابقة، فلم يبدأ هذا الطلب ولم يُحتسب عليك. أعد المحاولة بعد قليل.');
});

await check('a start refused because the project already runs a job follows that job here (audit UXD-02)', async () => {
  assert.ok(/if\(!refusedByServer\(e\)\)throw e;\s+await refusedGeneration\(e\);/.test(source), 'the generation awaits its refusal');
  assert.ok(/if\(!refusedByServer\(e\)\)throw e;\s+await refusedGeneration\(e,'التصميم',/.test(source), 'the design start awaits its refusal');
  for (const [code, running, words] of [
    ['DESIGNER_IN_PROGRESS', {id: 'D9', design: true}, 'يجري الآن تصميم كامل لهذا المشروع'],
    ['GENERATION_IN_PROGRESS', {id: 'G9', design: false}, 'تجري الآن مهمة لهذا المشروع']]) {
    const {t, context, storage, $} = setup({request: FITS, answer: failure(409, code, 'يوجد تصميم جارٍ لهذا المشروع. تابعه حتى ينتهي.'), running});
    await context.generation('A');
    assert.equal(t.requests.length, 1, 'sent once, never resent');
    const [bad, text] = t.statuses.at(-1);
    assert.ok(!bad && text.startsWith(words) && text.includes('بدأت من صفحة أو جهاز آخر') && text.includes('فلم يُرسل طلبك ولم يُحتسب عليك شيء') && text.includes('نتابعها هنا الآن'), text);
    assert.equal(t.refreshed, 1, 'the project is read again');
    assert.equal(context.pendingJob, running.id, 'the running job is followed, not the refused one');
    assert.equal(storage.get('job'), running.id);
    assert.deepEqual(t.polls, [0], 'its state is asked at once');
  }
  // No running job in the newest state (it ended meanwhile): the refusal is said as before.
  const {t, context} = setup({request: FITS, answer: failure(409, 'GENERATION_IN_PROGRESS', 'توجد مهمة جارية لهذا المشروع. تابعها حتى تنتهي.')});
  await context.generation('A');
  assert.equal(t.refreshed, 1); assert.equal(context.pendingJob, null); assert.deepEqual(t.polls, []);
  assert.ok(t.statuses.at(-1)[0] && t.statuses.at(-1)[1].startsWith('توجد مهمة جارية لهذا المشروع.'), t.statuses.at(-1)[1]);
});

await check('a refusal carries the reference the server logged it under (audit BE-03)', async () => {
  const answer = Object.assign(failure(429, 'ACS_RATE_LIMITED', 'تجاوزت حد التوليد. حاول لاحقًا.'), {requestId: 'req_0123456789abcdef'});
  const {t, context} = setup({request: FITS, answer});
  await context.generation('A');
  assert.ok(t.statuses.at(-1)[1].endsWith(' (رقم المرجع: req_0123456789abcdef)'), t.statuses.at(-1)[1]);
  for (const odd of [undefined, '', 'req 1<b>', 'x'.repeat(65)]) {
    const other = setup({request: FITS, answer: Object.assign(failure(429, 'ACS_RATE_LIMITED', 'تجاوزت حد التوليد. حاول لاحقًا.'), {requestId: odd})});
    await other.context.generation('A');
    assert.ok(!other.t.statuses.at(-1)[1].includes('رقم المرجع'), 'no reference for ' + JSON.stringify(odd));
  }
  // Run the shipped validation handler too. Its error must retain the
  // reference as well as the control that needs to clear the banner.
  const safe = source.match(/^function safeError\([^)]*\)\s*\{[\s\S]*?^\}/m);
  assert.ok(safe, 'validation handler found');
  const submitter = {id:'upload-next'};
  let alert;
  context.modelRefusal = () => null;
  context.status = (text,bad,options) => {alert = {text,bad,options};};
  vm.runInContext(safe[0], context);
  context.safeError(answer, submitter);
  assert.equal(alert.text, answer.message+' (رقم المرجع: req_0123456789abcdef)');
  assert.equal(alert.bad, true);
  assert.equal(alert.options.submitter, submitter);
});

await check('a loss after sending (no answer, or a 5xx) keeps the recovery flow on the same job', async () => {
  for (const answer of [failure(0, 'AUTH_NETWORK', 'تعذّر الاتصال. تحقق من الإنترنت وحاول مجددًا؛ لم تُحذف جلستك.'),
    failure(503, 'STORE_UNAVAILABLE', 'لم يصل تأكيد حفظ المهمة.'), failure(502, 'AUTH_INVALID_RESPONSE', 'استجابة خدمة الدخول غير مكتملة. حاول مجددًا.'),
    failure(408, 'AUTH_FAILED', 'تعذّر إكمال العملية. حاول مجددًا.')]) {
    const {t, context, storage, $} = setup({request: FITS, answer});
    await context.generation('A');
    const [bad, text] = t.statuses.at(-1);
    assert.ok(bad && text.startsWith('لم يصل تأكيد الطلب. استخدم متابعة المهمة'), text);
    assert.equal(context.pendingJob, 'J1', answer.code); assert.equal(storage.get('job'), 'J1', 'the job id stays for «متابعة المهمة»');
    assert.equal($('cwRecoverJob').hidden, false);
  }
  const ok = setup({request: FITS, answer: {job: {id: 'J1', state: 'RUNNING'}}});
  await ok.context.generation('A');
  assert.deepEqual(JSON.parse(JSON.stringify(ok.t.handled)), [{id: 'J1', state: 'RUNNING'}], 'an admitted job is followed');
});

await check('the paid dialog states the call ceiling the request sends', async () => {
  const three = {program: {levels: [{}, {}, {}]}};
  for (const [budget, reading, calls, words] of [['12', three, 12, 'حتى 12 طلبًا'], ['12', {}, 12, 'حتى 12 طلبًا'], ['10', three, 10, 'حتى 10 طلبات'], ['6', three, 6, 'حتى 6 طلبات'], ['3', three, 3, 'حتى 3 طلبات']]) {
    const {t, context} = setup({request: FITS, answer: {job: {id: 'J1', state: 'RUNNING'}}, budget, reading});
    await context.generation('A');
    assert.equal(t.requests[0].max_provider_calls, calls);
    // Rule 5 (live QA 2026-12-02): the cost said one way everywhere: AI requests, free in the trial; never «الرصيد».
    assert.ok(t.confirms[0].includes(words) && t.confirms[0].includes('من ثلاث إلى عشر دقائق') && t.confirms[0].includes('التكلفة: ' + words + ' للذكاء الاصطناعي، مجانًا في الفترة التجريبية')
      && !t.confirms[0].includes('رصيد'), t.confirms[0]);
  }
});

console.log('GENERATION PREFLIGHT: ' + passed + ' passed');
