/* «فهمنا من وصفك» before a full design (public/app/ui/brief-list.mjs): what it says, what it shows of the
   server's list, and how a reading is asked for, followed, corrected and given up. Node only, no browser,
   no network: the server is lib_reading_server.cjs, which refuses an unknown field, and time is a counter.
   Run: node tests/remediation/test_reading_list_page.mjs */
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import * as L from '../../public/app/ui/brief-list.mjs';
import {buildStatedProgram} from '../../public/app/core/brief-program.mjs';
import {boxClashes, startReading} from '../../public/app/ui/design-start.mjs';
const {HOME, LONG, Reader, listed, home, long} = createRequire(import.meta.url)('./lib_reading_server.cjs');

const settle = async () => {for (let i = 0; i < 30; i++) await Promise.resolve();};
// One customer at one project: his server, his page's clock, and what the page asked for.
function at(server, {text = HOME, type = null, project = 'p1', world = null} = {}) {
  world ||= {time: 1_000_000, timers: [], sent: []};
  const api = async sent => {
    world.sent.push(sent);
    if (sent.action === 'state') return server.change('state', {});
    const got = server.before(sent.action, structuredClone(sent));
    if (got.status !== 200) throw Object.assign(new Error(got.body.error.message), {code: got.body.error.code, status: got.status});
    return got.body;
  };
  const events = [], flow = L.readingFlow({api, project, text, type, id: () => 'job-' + ++at.n, now: () => world.time,
    later: (fn, ms) => {const t = {fn, at: world.time + ms}; world.timers.push(t); return t;}, cancel: t => {world.timers = world.timers.filter(x => x !== t);}}, e => events.push(e));
  const pass = async ms => {
    const end = world.time + ms;
    for (;;) {
      await settle();
      const next = world.timers.filter(t => t.at <= end).sort((a, b) => a.at - b.at)[0];
      if (!next) break;
      world.timers = world.timers.filter(t => t !== next); world.time = Math.max(world.time, next.at); next.fn();
    }
    world.time = end; await settle();
  };
  const texts = () => flow.view().groups.flatMap(g => g.lines.map(l => l.text));
  return {flow, world, events, pass, texts, sent: action => world.sent.filter(s => s.action === action), line: n => flow.view().groups.flatMap(g => g.lines).find(l => l.n === n)};
}
at.n = 0;
const opened = async (server = new Reader(), more) => {L.forgetReadings(); const c = at(server, more); c.flow.start(); await c.pass(3000); assert.equal(c.flow.phase, 'list', c.flow.why); return c;};

const cases = [
  // ── its words ──
  ['Numbers are counted as they are said in Arabic, and a passing time is no promise', () => {
    assert.equal(L.elapsedText(0), 'مضى من الوقت: 0 ثانية.');
    assert.deepEqual([1, 2, 7, 12].map(s => L.elapsedText(s * 1000)), ['مضى من الوقت: ثانية واحدة.', 'مضى من الوقت: ثانيتان.', 'مضى من الوقت: 7 ثوانٍ.', 'مضى من الوقت: 12 ثانية.']);
    assert.equal(L.elapsedText(65_000), 'مضى من الوقت: دقيقة و5 ثوانٍ.');
    assert.equal(L.elapsedText(120_000), 'مضى من الوقت: دقيقتان.');
    assert.deepEqual([1, 2, 5, 32].map(L.moreText), ['اعرض بندًا آخر', 'اعرض بندين آخرين', 'اعرض 5 بنود أخرى', 'اعرض 32 بندًا آخر']);
    assert.deepEqual([1, 2, 3].map(L.questionsText), ['سؤال واحد قبل أن تبدأ', 'سؤالان قبل أن تبدأ', '3 أسئلة قبل أن تبدأ']);
    assert.equal(L.readText(12, 2), 'قرأنا وصفك: 12 بندًا، وسؤالان لك.');
    assert.equal(L.readText(1, 0), 'قرأنا وصفك: بند واحد.');
  }],
  ['Every sentence is Arabic, names no service, and promises no time', () => {
    for (const [key, text] of Object.entries(L.TEXT)) {
      assert.match(text, /[\u0600-\u06FF]/, key);
      assert.doesNotMatch(text, /[A-Za-z]/, key);
      assert.doesNotMatch(text, /خلال|يستغرق|تستغرق|الخادم|نموذج/, key);
    }
  }],
  ['A number is read in his digits, and anything else is no number', () => {
    assert.deepEqual(['5', '٥', ' ١٢ ', '۷'].map(L.wholeNumber), [5, 5, 12, 7]);
    assert.deepEqual(['', '4.5', 'خمسة', '-2', '1234567'].map(L.wholeNumber), [null, null, null, null, null]);
  }],
  ['A description the server would refuse is not read: today\'s start', () => {
    assert.equal(L.readable('فيلا دورين'), false);
    assert.equal(L.readable('ا'.repeat(20)), true);
    assert.equal(L.readable('ا'.repeat(20_001)), false);
  }],
  ['The reason of a failure is said once, without the ways on that stand as buttons', () => {
    assert.equal(L.whyText('تعذّرت قراءة وصفك آليًا الآن: لم يصل الرد في وقته. ابدأ بوصفك كما كتبته، أو أعد المحاولة.'), 'لم يصل الرد في وقته.');
    assert.equal(L.whyText('بلغت حد الطلبات في الساعة. حاول بعد قليل.'), 'بلغت حد الطلبات في الساعة. حاول بعد قليل.');
    assert.equal(L.whyText('HTTP 500'), '');
    assert.equal(L.whyText(null), '');
  }],
  // ── the list ──
  ['A line offers only what the server says may be done with it', () => {
    assert.deepEqual(L.changeOf({n: 6, change: ['drop', 'value'], value: 4, min: 1, max: 40}), {drop: true, state: false, value: {now: 4, min: 1, max: 40}});
    assert.deepEqual(L.changeOf({n: 8, change: ['drop', 'state']}), {drop: true, state: true, value: null});
    assert.deepEqual(L.changeOf({n: 1, text: 'بلا أزرار'}), {drop: false, state: false, value: null});
    assert.deepEqual(L.changeOf({n: null, change: ['drop']}), {drop: false, state: false, value: null}, 'a line with no number can not be named to the server');
    assert.equal(L.changeOf({n: 1, change: ['value'], value: '4', min: 1, max: 9}).value, null);
  }],
  ['A reading that can not be shown is a failed one', () => {
    assert.equal(L.groupsOf(null), null);
    assert.deepEqual(L.groupsOf([]), []);
    assert.deepEqual(L.groupsOf([{title: 'نوع المبنى', lines: [{n: null, text: 'فيلا'}, {n: 2}, null]}, {title: 3, lines: []}]), [{title: 'نوع المبنى', lines: [{n: null, text: 'فيلا'}]}]);
  }],
  ['What a question asks stands above and is not said again in the list', async () => {
    const c = await opened(), view = c.flow.view();
    assert.deepEqual(view.questions.map(q => [q.n, q.answer, q.left]), [[7, null, false]]);
    assert.ok(!view.groups.some(g => g.kind === 'ask'));
    assert.deepEqual(view.groups.map(g => g.kind), ['type', 'site', 'building', 'rooms', 'refused', 'mentioned']);
  }],
  ['A short list is whole; a long one opens with what changes the building most and counts the rest', () => {
    const show = book => {const l = listed(book); return L.listView({base: {facts: l.facts, questions: l.questions}, facts: l.facts, questions: l.questions});};
    const short = L.foldList(show(home()).groups);
    assert.equal(short.hidden, 0);
    const groups = show(long()).groups, folded = L.foldList(groups), seen = folded.groups.flatMap(g => g.lines);
    assert.ok(seen.length <= 12 && seen.length >= 8, String(seen.length));
    assert.equal(folded.hidden + seen.length, folded.total);
    assert.deepEqual(folded.groups.map(g => g.kind).slice(0, 5), ['type', 'site', 'building', 'rooms', 'refused']);
    assert.deepEqual(folded.groups.find(g => g.kind === 'refused').lines.map(l => l.text), ['بلا مسبح', 'بلا قبو'], 'a refusal is a requirement: never folded behind thirty rooms');
    assert.equal(folded.groups.find(g => g.kind === 'rooms').total, 30);
    const all = L.foldList(groups, true);
    assert.equal(all.hidden, 0); assert.equal(all.groups.flatMap(g => g.lines).length, folded.total);
    const kept = L.foldList(groups, false, l => l.n === 30);
    assert.ok(kept.groups.flatMap(g => g.lines).some(l => l.n === 30), 'a line he touched stays in sight');
  }],
  ['No button hides one line or two', () => {
    const groups = [{title: 'أ', kind: 'rooms', lines: Array.from({length: 13}, (_, i) => ({key: String(i)}))}];
    assert.equal(L.foldList(groups).hidden, 3);
    groups[0].lines.pop(); assert.equal(L.foldList(groups).hidden, 0);
  }],
  // ── asking and waiting ──
  ['The reading is asked for with exactly the contract\'s fields, once, and followed by its own number', async () => {
    const server = new Reader({polls: 3}); L.forgetReadings();
    const c = at(server, {type: 'villa'}); c.flow.start(); await c.pass(0);
    assert.equal(c.flow.phase, 'waiting');
    assert.deepEqual(c.world.sent, [{action: 'read_brief', facts: true, job_id: c.world.sent[0].job_id, brief: HOME, confirmed: true, max_provider_calls: 1, building_type: 'villa'}]);
    await c.pass(12_000);
    assert.equal(c.flow.phase, 'list');
    assert.equal(c.sent('read_brief').length, 1);
    assert.ok(c.sent('job').every(s => s.job_id === c.world.sent[0].job_id));
    assert.deepEqual(server.refusals, []);
    assert.equal(c.flow.asked, true, 'one request was made, and is said');
  }],
  ['Pressed again while it runs, the same reading is followed and its clock goes on', async () => {
    const server = new Reader(); server.held = true; L.forgetReadings();
    const a = at(server); a.flow.start(); await a.pass(9000);
    assert.equal(a.flow.clock(), 9000);
    a.flow.stop(); await a.pass(4000);
    const asked = a.world.sent.length;
    await a.pass(60_000); assert.equal(a.world.sent.length, asked, 'nobody waits, nothing is asked');
    const b = at(server, {world: a.world}); b.flow.start(); await b.pass(0);
    assert.equal(b.flow.clock(), 73_000);
    server.held = false; await b.pass(5000);
    assert.equal(b.flow.phase, 'list'); assert.equal(b.sent('read_brief').length, 1); assert.equal(server.reads, 1);
  }],
  ['Pressed again before the first answer arrived, one call is made and not two', async () => {
    const server = new Reader(); L.forgetReadings();
    const a = at(server); a.flow.start(); a.flow.stop();
    const b = at(server, {world: a.world}); b.flow.start(); await b.pass(5000);
    assert.equal(b.flow.phase, 'list'); assert.equal(b.sent('read_brief').length, 1);
  }],
  ['Words changed while the reading ran: the old one is let end, then the new words are read', async () => {
    const server = new Reader(); server.held = true; L.forgetReadings();
    const a = at(server); a.flow.start(); await a.pass(3000); a.flow.stop();
    const b = at(server, {world: a.world, text: LONG}); b.flow.start(); await b.pass(3000);
    assert.equal(b.flow.phase, 'waiting'); assert.equal(b.flow.other, true);
    assert.equal(b.sent('read_brief').length, 1, 'the project holds one job: the second is not sent to be refused');
    server.held = false; await b.pass(9000);
    assert.equal(b.flow.phase, 'list');
    assert.deepEqual(b.sent('read_brief').map(s => s.brief), [HOME, LONG]);
    assert.ok(b.texts().includes('بلا مسبح'));
  }],
  ['A reading begun in another tab, or before the page was loaded again, is followed and then taken for free', async () => {
    const server = new Reader({polls: 2}); L.forgetReadings();
    const first = at(server); first.flow.start(); await first.pass(0); first.flow.stop();
    L.forgetReadings();   // the page was loaded again
    const c = at(server); c.flow.start(); await c.pass(15_000);
    assert.equal(c.flow.phase, 'list'); assert.equal(server.reads, 1); assert.equal(c.flow.asked, false, 'no request was made this time');
    assert.deepEqual(server.refusals, []);
  }],
  ['Another job in the project is refused in the server\'s own words, with nothing waited for', async () => {
    const server = new Reader(); server.running = {id: 'design-1', at: '2026-12-31T10:00:00Z', brief: 'تصميم'}; L.forgetReadings();
    const c = at(server), change = server.change.bind(server);
    server.change = (a, b) => {const s = change(a, b); s.running_job.kind = 'design'; return s;};
    c.flow.start(); await c.pass(5000);
    assert.equal(c.flow.phase, 'refused'); assert.equal(c.flow.refused.code, 'GENERATION_IN_PROGRESS');
  }],
  ['A type that is closed, or a sign-in that ended, is a refusal and not a failed reading', async () => {
    for (const e of [['TRIAL_TYPE_CLOSED', 409], ['AUTH_REQUIRED', 401]]) {
      const server = new Reader(); server.read = () => {throw new (server.constructor === Reader ? Error : Error)('x');};
      L.forgetReadings();
      const c = at({before: () => ({status: e[1], body: {error: {code: e[0], message: 'هذا النوع غير متاح الآن.'}}}), change: () => ({})});
      c.flow.start(); await c.pass(1000);
      assert.equal(c.flow.phase, 'refused', e[0]);
    }
  }],
  // ── a lost connection ──
  ['A lost answer to the start sends the same request again, never another reading', async () => {
    const server = new Reader(); L.forgetReadings();
    const c = at(server), before = server.before.bind(server); let lost = 0;
    server.before = (a, s) => {const answer = before(a, s); if (a === 'read_brief' && !lost++) throw new Error('no connection'); return answer;};
    c.flow.start(); await c.pass(0);
    assert.equal(c.flow.phase, 'waiting'); assert.equal(c.flow.lost, true);
    await c.pass(8000);
    assert.equal(c.flow.phase, 'list'); assert.equal(server.reads, 1);
    assert.equal(new Set(c.sent('read_brief').map(s => s.job_id)).size, 1);
  }],
  ['A connection that comes back goes on; one that does not ends in a failure he can start from', async () => {
    const server = new Reader({polls: 2}); L.forgetReadings();
    const c = at(server); c.flow.start(); await c.pass(1000);
    server.down = true; await c.pass(20_000);
    assert.deepEqual([c.flow.phase, c.flow.lost], ['waiting', true]);
    server.down = false; await c.pass(6000);
    assert.equal(c.flow.phase, 'list');
    const other = new Reader(); L.forgetReadings(); const d = at(other); d.flow.start(); await d.pass(0); other.down = true; await d.pass(70_000);
    assert.equal(d.flow.phase, 'failed'); assert.equal(d.flow.why, L.TEXT.lostWhy); assert.equal(d.flow.command(), null);
    other.down = false; d.flow.retry(); await d.pass(5000);
    assert.equal(d.flow.phase, 'list'); assert.equal(other.reads, 1, 'the same reading, not a second');
  }],
  // ── failure ──
  ['A failed reading says why, starts nothing, and another try is another reading', async () => {
    const server = new Reader(); server.fails = ['ACS_TIMEOUT', 'تعذّرت قراءة وصفك آليًا الآن: لم يصل الرد في وقته. ابدأ بوصفك كما كتبته، أو أعد المحاولة.']; L.forgetReadings();
    const c = at(server); c.flow.start(); await c.pass(4000);
    assert.deepEqual([c.flow.phase, c.flow.why, c.flow.command()], ['failed', 'لم يصل الرد في وقته.', null]);
    server.fails = null; c.flow.retry(); await c.pass(4000);
    assert.equal(c.flow.phase, 'list'); assert.equal(server.reads, 2);
  }],
  ['A stored reading that can not be read is a failure too', async () => {
    const server = new Reader(); server.view = job => ({job: {id: job.id, state: job.state, facts: job.state === 'SUCCEEDED' ? null : undefined, questions: []}}); L.forgetReadings();
    const c = at(server); c.flow.start(); await c.pass(4000);
    assert.deepEqual([c.flow.phase, c.flow.why], ['failed', L.TEXT.emptyWhy]);
  }],
  ['A reading that never ends is given up without a promise', async () => {
    const server = new Reader(); server.held = true; L.forgetReadings();
    const c = at(server); c.flow.start(); await c.pass(L.LONG_MS + 5000);
    assert.deepEqual([c.flow.phase, c.flow.why], ['failed', L.TEXT.lateWhy]);
  }],
  // ── correcting ──
  ['A number is his at once, is sent when he stops pressing, and the server\'s words come back', async () => {
    const c = await opened();
    c.flow.change(6, {value: 5}, true); c.flow.change(6, {value: 6}, true);
    assert.deepEqual(c.flow.command().changes, {6: {value: 6}}, 'started this instant, it would be sent');
    assert.equal(c.line(6).mark, 'صحّحته إلى 6'); assert.equal(c.line(6).text, '4 غرف نوم في الدور الأول', 'the page writes no line of its own');
    await c.pass(1000);
    assert.equal(c.sent('answer_reading').length, 1); assert.equal(c.line(6).text, '6 غرف نوم في الدور الأول');
    c.flow.change(6, {value: 4}, true);
    assert.deepEqual(c.flow.command().changes, {}, 'back to what was read is no change');
    await c.pass(1000); assert.equal(c.line(6).text, '4 غرف نوم في الدور الأول'); assert.equal(c.line(6).mark, '');
  }],
  ['What he wants and what he does not turn round, and a dropped line can be taken back', async () => {
    const c = await opened(), kind = n => c.flow.view().groups.find(g => g.lines.some(l => l.n === n)).kind;
    c.flow.change(8, {state: 'ruled_out'}); await c.pass(0);
    assert.deepEqual([kind(8), c.line(8).text, c.line(8).ruledOut], ['refused', 'بلا مصعد', true]);
    c.flow.change(9, {state: 'asked'}); await c.pass(0);
    assert.deepEqual([kind(9), c.line(9).text], ['rooms', 'قبو']);
    const place = c.texts().indexOf('صالة في الدور الأرضي');
    c.flow.change(4, {drop: true}); await c.pass(0);
    assert.equal(c.line(4).dropped, true); assert.equal(c.texts().indexOf('صالة في الدور الأرضي'), place, 'it stays in its place, struck out');
    c.flow.change(4, null); await c.pass(0);
    assert.equal(c.line(4).dropped, false);
    c.flow.change(8, {state: 'asked'}); c.flow.change(9, {state: 'ruled_out'}); await c.pass(0);
    assert.deepEqual(c.flow.command().changes, {}); assert.equal(kind(9), 'refused');
  }],
  ['A dropped line that was alone in its group keeps the group in its place', async () => {
    const c = await opened(); c.flow.change(2, {drop: true}); await c.pass(0);
    assert.deepEqual(c.flow.view().groups.map(g => g.kind), ['type', 'site', 'building', 'rooms', 'refused', 'mentioned']);
  }],
  ['A question is answered, answered otherwise, left, and never needed', async () => {
    const c = await opened(), q = () => c.flow.view().questions[0];
    assert.deepEqual(c.flow.command(), {job_id: c.sent('read_brief')[0].job_id, answers: {}, changes: {}}, 'he may start with it open');
    c.flow.answer(7, 'room'); await c.pass(0);
    assert.equal(q().answer, 'room'); assert.ok(c.texts().includes('حمام لكل غرفة'));
    c.flow.answer(7, 'building'); await c.pass(0); assert.ok(c.texts().includes('حمام في المبنى كله'));
    c.flow.leave(7); await c.pass(0);
    assert.deepEqual([q().answer, q().left, c.flow.command().answers], [null, true, {}]);
    assert.ok(!c.texts().some(t => t.startsWith('حمام')));
  }],
  ['A question his own change raises is asked, and goes when he takes the change back', async () => {
    const c = await opened(), asked = () => c.flow.view().questions.map(q => q.n);
    c.flow.change(1, {value: 1}); await c.pass(0);
    assert.deepEqual(asked(), [7, 6]);
    assert.ok(!c.texts().includes('4 غرف نوم'), 'its line stands above, as the question');
    c.flow.answer(6, 'n1'); await c.pass(0);
    assert.deepEqual([asked(), c.flow.command().answers], [[7, 6], {6: 'n1'}], 'answered, it stays with his answer pressed');
    c.flow.change(1, null); await c.pass(0);
    assert.deepEqual([asked(), c.flow.command()], [[7], {job_id: c.flow.command().job_id, answers: {}, changes: {}}], 'nothing is left of it to be refused');
    assert.ok(c.texts().includes('4 غرف نوم في الدور الأول'));
  }],
  ['A question that a change settled is not asked any more; the next ones in the queue do not take its place', () => {
    const q = n => ({n, why: 'G7', quote: 'ق' + n, text: 'سؤال ' + n, choices: [{code: 'n' + n, text: 'هذا'}]});
    const line = n => ({n, text: 'بند ' + n, quote: 'ق' + n, change: ['drop']}), facts = [{title: 'نحتاج تأكيدك', lines: [1, 2, 3, 4].map(line)}];
    const see = more => {const v = L.listView({base: {facts, questions: [1, 2, 3].map(q)}, facts, questions: [1, 2, 3].map(q), ...more}); return [v.questions.map(x => x.n), v.groups.flatMap(g => g.lines.map(l => l.n))];};
    assert.deepEqual(see({}), [[1, 2, 3], [4]]);
    assert.deepEqual(see({questions: [1, 3, 4].map(q)}), [[1, 3], [2, 4]], 'two is no longer asked, four was in the list from the start');
    assert.deepEqual(see({questions: [1, 3].map(q), answers: {2: 'n2'}}), [[1, 2, 3], [4]]);
    assert.deepEqual(see({questions: [1, 3].map(q), accepted: {answers: {2: 'n2'}}}), [[1, 2, 3], [4]], 'taken back a moment ago: it waits for the server and does not jump');
  }],
  ['A box that says otherwise than his words is said once: beside the list, or as the question that quotes it', () => {
    const brief = 'فيلا من دورين على أرض 20 × 30 م', own = [], stated = buildStatedProgram({brief, width: '25', depth: '', levels: '3'}, own);
    const clashes = boxClashes(own, stated.requirements, ['خانة أخرى تخالف وصفك.']);
    assert.deepEqual(clashes.map(c => c.lines), [['عدد الأدوار: 3'], ['عرض الموقع (م): 25'], []]);
    assert.ok(clashes.every(c => own.includes(c.said) || c.said === 'خانة أخرى تخالف وصفك.'));
    const asks = text => L.openClashes(clashes, [{n: 4, text}]).map(c => c.lines.length ? c.lines[0] : '-');
    assert.deepEqual(asks('كتبتَ «ولكل غرفة حمام». هل هذا لكل غرفة؟'), ['عدد الأدوار: 3', 'عرض الموقع (م): 25', '-']);
    assert.deepEqual(asks('كتبتَ «دورين» وكتبتَ «عدد الأدوار: 3». أيهما تريد؟'), ['عرض الموقع (م): 25', '-']);
    assert.deepEqual(clashes.map(c => c.held), ['عدد الأدوار 3', 'عرض الأرض 25 م', ''], 'what is held of his boxes, as today\'s dialog says it');
    assert.equal(L.boxesNote(clashes.slice(0, 2)), 'عدّل وصفك أو الخانة إن أردت. إن بدأت الآن نأخذ بما كتبته في الخانات: عدد الأدوار 3، عرض الأرض 25 م.');
    assert.equal(L.boxesNote(clashes.slice(2)), 'عدّل وصفك أو الخانة إن أردت. إن بدأت الآن يحسمه المصمم ويكتب لك ما أخذ به في افتراضات التصميم.');
    const two = []; buildStatedProgram({brief: 'فيلا من دورين. البيت ثلاثة أدوار على أرض 20 × 30 م', width: '', depth: '', levels: ''}, two);
    assert.equal(two.length, 1); assert.deepEqual(boxClashes(two, []), [], 'his words against themselves are the reading\'s to ask');
  }],
  ['Both lines of one question stand in it, and neither is listed again as unsure', () => {
    const q = {n: 1, why: 'G7', quote: 'دورين', text: 'كتبتَ «دورين» وكتبتَ «عدد الأدوار: 3». أيهما تريد؟', choices: [{code: 'n1', text: 'دورين'}, {code: 'n2', text: 'عدد الأدوار: 3'}]};
    const facts = [{title: 'الغرف والعناصر', lines: [{n: 3, text: 'صالة'}]}, {title: 'نحتاج تأكيدك', lines: [{n: 1, text: 'دورين'}, {n: 2, text: 'عدد الأدوار: 3'}, {n: 4, text: 'مدخل'}]}];
    assert.deepEqual(L.listView({base: {facts, questions: [q]}, facts, questions: [q]}).groups.map(g => g.lines.map(l => l.n)), [[3], [4]]);
    // what happens if he leaves it: his box holds, or the designer decides
    const clash = {said: '', shown: '', lines: ['عدد الأدوار: 3'], held: 'عدد الأدوار 3'};
    assert.equal(L.leftNote({...q, left: false, answer: null}, [clash]), 'إن تركته نأخذ بما كتبته في الخانات: عدد الأدوار 3.');
    assert.equal(L.leftNote({...q, left: false, answer: 'n1'}, [clash]), '');
    assert.equal(L.leftNote({...q, left: false, answer: null}, []), '');
    assert.equal(L.leftNote({...q, left: true, answer: null}, []), L.TEXT.leftNote);
  }],
  ['What a line is now is the server\'s word, wherever it stands', () => {
    const facts = [{title: 'الغرف والعناصر', lines: [{n: 1, text: 'بلا مسبح', quote: 'بدون مسبح', change: ['drop', 'state'], state: 'ruled_out'}]}];
    assert.equal(L.listView({base: {facts, questions: []}, facts}).groups[0].lines[0].ruledOut, true);
  }],
  ['Without a connection his change is kept, said, sent again, and goes with the start', async () => {
    const server = new Reader(), c = await opened(server);
    server.down = true; c.flow.change(6, {value: 5}); await c.pass(0);
    assert.equal(c.flow.late, true); assert.deepEqual(c.flow.command().changes, {6: {value: 5}}); assert.equal(c.line(6).mark, 'صحّحته إلى 5');
    server.down = false; await c.pass(L.AGAIN_MS + 100);
    assert.equal(c.flow.late, false); assert.equal(c.line(6).text, '5 غرف نوم في الدور الأول');
  }],
  ['A busy server does not undo his change: it is sent again, and not for ever', async () => {
    const server = new Reader(), c = await opened(server);
    server.busy = 1; c.flow.change(6, {value: 5}); await c.pass(0);
    assert.deepEqual([c.flow.late, c.flow.note, c.flow.command().changes], [true, '', {6: {value: 5}}]);
    await c.pass(L.AGAIN_MS + 100); assert.equal(c.line(6).text, '5 غرف نوم في الدور الأول'); assert.equal(c.flow.late, false);
    server.busy = 1000; c.flow.change(6, {value: 7}); await c.pass(10 * 60_000);
    assert.ok(server.answers < 20, String(server.answers)); assert.deepEqual(c.flow.command().changes, {6: {value: 7}}, 'it still goes with the start');
  }],
  ['A change the server does not take is put back and said, and the ones before it stay', async () => {
    const server = new Reader(), c = await opened(server);
    c.flow.change(6, {value: 5}); await c.pass(0);
    c.flow.change(2, {value: 9}); await c.pass(0);
    assert.deepEqual(c.flow.command().changes, {6: {value: 5}}); assert.equal(c.flow.note, L.TEXT.notTaken); assert.equal(c.flow.phase, 'list');
  }],
  ['Sixty changes are the most, and the next one is said and not lost in silence', async () => {
    const c = await opened(new Reader(), {text: LONG});
    for (let n = 0; n < 60; n++) c.flow.change(1000 + n, {drop: true});
    c.flow.change(4, {drop: true});
    assert.equal(Object.keys(c.flow.command().changes).length, 60); assert.equal(c.flow.note, L.TEXT.tooMany);
  }],
  ['An older answer that arrives last does not write over the newer one', async () => {
    const server = new Reader(), c = await opened(server), before = server.before.bind(server), waits = [];
    const flow = c.flow; let held = true;
    server.before = (a, s) => before(a, s);
    const api = server.answer.bind(server); server.answer = s => {const r = api(s); if (held) {held = false; waits.push(r);} return r;};
    flow.change(6, {value: 5}); flow.change(6, {value: 7}); await c.pass(0);
    assert.equal(c.line(6).text, '7 غرف نوم في الدور الأول');
  }],
  // ── coming back ──
  ['Closed and opened again, his answers and changes are there and nothing is read twice', async () => {
    const server = new Reader(), a = await opened(server);
    a.flow.change(6, {value: 5}); a.flow.answer(7, 'room'); await a.pass(0); a.flow.stop();
    const asked = a.world.sent.length, b = at(server, {world: a.world}); b.flow.start(); await b.pass(0);
    assert.equal(b.flow.phase, 'list'); assert.equal(a.world.sent.length, asked);
    assert.deepEqual(b.flow.command(), {...a.flow.command()}); assert.equal(b.line(6).text, '5 غرف نوم في الدور الأول');
    const c = at(server, {world: a.world, text: LONG}); c.flow.start(); await c.pass(4000);
    assert.deepEqual([c.flow.command().answers, c.flow.command().changes], [{}, {}], 'other words, another reading');
    const d = at(server, {world: a.world, project: 'p2'}); d.flow.start(); await d.pass(4000);
    assert.deepEqual(d.flow.command().changes, {}, 'another project has its own');
  }],
  ['Another type of building asks for the list again, free, and keeps his changes', async () => {
    const server = new Reader(), a = await opened(server); a.flow.change(6, {value: 5}); await a.pass(0); a.flow.stop();
    const b = at(server, {world: a.world, type: 'villa'}); b.flow.start(); await b.pass(3000);
    assert.equal(b.flow.phase, 'list'); assert.equal(server.reads, 1); assert.equal(b.sent('read_brief').at(-1).building_type, 'villa');
    assert.deepEqual(b.flow.command().changes, {6: {value: 5}}); assert.equal(b.line(6).text, '5 غرف نوم في الدور الأول');
    assert.deepEqual(server.types, ['(stored)', 'villa'], 'the old reading holds the old type: the new one is said with his changes');
    b.flow.stop(); const c = at(server, {world: a.world}); c.flow.start(); await c.pass(3000);
    assert.equal(server.types.at(-1), null, 'and none, when he chose none');
  }],
  // ── out of date ──
  ['A start refused as out of date is read again and said; twice in a row, he starts as he wrote', async () => {
    const server = new Reader(), a = await opened(server); a.flow.change(6, {value: 5}); await a.pass(0); a.flow.stop();
    const stale = Object.assign(new Error('تغيّر وصفك بعد قراءته. نقرؤه من جديد قبل التصميم.'), {code: 'READING_STALE', status: 409});
    assert.equal(a.flow.stale(new Error('x')), false); assert.equal(a.flow.stale(stale), true);
    const b = at(server, {world: a.world}); b.flow.start(); assert.equal(b.flow.note, stale.message); await b.pass(3000);
    assert.equal(b.flow.phase, 'list'); assert.equal(b.flow.note, L.TEXT.redo, 'his change was for the old list: he is told');
    b.flow.stop(); assert.equal(b.flow.stale(stale), true);
    const c = at(server, {world: a.world}); c.flow.start(); await c.pass(1000);
    assert.deepEqual([c.flow.phase, c.flow.why, c.flow.command()], ['failed', L.TEXT.staleWhy, null]);
    c.flow.retry(); await c.pass(3000); assert.equal(c.flow.phase, 'list');
  }],
  ['A list that is out of date while he corrects it is read again in place', async () => {
    const server = new Reader(), c = await opened(server);
    server.stale = 1; c.flow.change(6, {value: 5}); await c.pass(4000);
    assert.equal(c.flow.phase, 'list'); assert.equal(c.flow.note, L.TEXT.redo); assert.deepEqual(c.flow.command().changes, {});
    c.flow.change(6, {value: 5}); await c.pass(1000); assert.equal(c.line(6).text, '5 غرف نوم في الدور الأول');
  }],
  // ── the switch ──
  ['Without the server\'s word the list is not even fetched', async () => {
    const api = () => {throw new Error('asked');};
    for (const state of [null, {}, {reading_facts: false}, {reading_facts: 'true'}]) assert.equal(await startReading(state, {api, project: 'p', text: HOME}), null);
    assert.equal(await startReading({reading_facts: true}, {api, project: 'p', text: 'فيلا'}), null, 'too short to be read');
    assert.equal(typeof (await startReading({reading_facts: true}, {api, project: 'p', text: HOME})).open, 'function');
  }],
];
let failed = 0;
for (const [name, body] of cases) {
  try {await body(); console.log('PASS: ' + name);}
  catch (e) {failed++; console.log('FAIL: ' + name + '\n  ' + String(e.stack || e).slice(0, 900));}
}
console.log(`test_reading_list_page: ${cases.length - failed} of ${cases.length} passed`);
process.exitCode = failed ? 1 : 0;
