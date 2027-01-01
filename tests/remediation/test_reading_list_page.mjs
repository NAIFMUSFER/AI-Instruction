/* «فهمنا من وصفك» before a full design (public/app/ui/brief-list.mjs): what it says, what it shows of the
   server's list, and how a reading is asked for, followed, corrected and given up. Node only, no browser,
   no network: the server is lib_reading_server.cjs, which refuses an unknown field, and time is a counter.
   Run: node tests/remediation/test_reading_list_page.mjs */
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import * as L from '../../public/app/ui/brief-list.mjs';
import {buildStatedProgram} from '../../public/app/core/brief-program.mjs';
import {boxClashes, startReading} from '../../public/app/ui/design-start.mjs';
const {HOME, LONG, MORE, Reader, listed, home, long, again} = createRequire(import.meta.url)('./lib_reading_server.cjs');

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
// The page's storage and sign-in, for what is kept on the device. who: the account and project, as boot/engine-guard.js says it.
function device(who = 'acs_local_project:user-1:p1') {
  const held = new Map(), d = {held, who};
  globalThis.window = {ACS_AUTH: {storageScope: () => d.who}};
  Object.defineProperty(globalThis, 'localStorage', {configurable: true, writable: true, value: {getItem: k => held.get(k) ?? null, setItem: (k, v) => {held.set(k, String(v));}, removeItem: k => {held.delete(k);}, key: i => [...held.keys()][i] ?? null, get length() {return held.size;}}});
  d.end = () => {delete globalThis.window; delete globalThis.localStorage;};
  return d;
}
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
  ['What a reading cost and what a change opens are said in plain words', () => {
    assert.equal(L.TEXT.asked, 'قرأ الذكاء الاصطناعي وصفك مرة واحدة. لم يبدأ التصميم بعد.');
    assert.equal(L.TEXT.raised, 'تغييرك هذا يحتاج جوابًا منك.');
  }],
  // ── the list ──
  ['The list of what goes to the designer as he wrote it is known by its title of today and by the next one', () => {
    for (const title of ['يصل إلى المصمم كما كتبتَه، ولا يقيسه ACS', 'يصل إلى المصمم كما كتبتَه، ولا نفحصه آليًا']) assert.equal(L.kindOf({title}), 'wishes', title);
  }],
  ['Things he asked for with no number are shown as they come, without a one that is not his', () => {
    const facts = [{title: 'الغرف والعناصر', lines: [{n: 1, text: 'محلات في الدور الأرضي', quote: 'محلات', change: ['drop', 'state'], state: 'asked'}, {n: 2, text: 'مكاتب', quote: 'مكاتب', change: ['drop', 'value', 'state'], min: 1, max: 10000, state: 'asked'}]}];
    const [shops, offices] = L.listView({base: {facts, questions: []}, facts}).groups[0].lines;
    assert.deepEqual([shops.text, shops.can], ['محلات في الدور الأرضي', {drop: true, state: true, value: null}]);
    assert.deepEqual([offices.text, offices.can], ['مكاتب', {drop: true, state: true, value: {now: null, min: 1, max: 10000}}], 'he may give the number himself');
  }],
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
    assert.ok(seen.length <= 20 && seen.length >= 8, String(seen.length));
    assert.equal(folded.hidden + seen.length, folded.total);
    assert.deepEqual(folded.groups.map(g => g.kind).slice(0, 5), ['type', 'site', 'building', 'rooms', 'refused']);
    assert.deepEqual(folded.groups.find(g => g.kind === 'refused').lines.map(l => l.text), ['بلا مسبح', 'بلا قبو'], 'a refusal is a requirement: never folded behind thirty rooms');
    assert.equal(folded.groups.find(g => g.kind === 'rooms').total, 30);
    const all = L.foldList(groups, true);
    assert.equal(all.hidden, 0); assert.equal(all.groups.flatMap(g => g.lines).length, folded.total);
    const kept = L.foldList(groups, false, l => l.n === 30);
    assert.ok(kept.groups.flatMap(g => g.lines).some(l => l.n === 30), 'a line he touched stays in sight');
  }],
  ['Of a long list he sees first what has a number or a size, then what he asked for by name, in his own order', () => {
    const line = (n, text, more = {}) => ({n, text, quote: 'ق' + n, change: ['drop', 'state'], state: 'asked', ...more}), one = {change: ['drop', 'value', 'state'], value: 1, min: 1, max: 40};
    const plain = ['صالة', 'مجلس رجال', 'مجلس نساء', 'مطبخ', 'غرفة غسيل', 'غرفة خادمة', 'غرفة سائق', 'مخزن', 'مكتب', 'مكتبة', 'مصلى', 'غرفة طعام', 'غرفة ملابس', 'بهو', 'مغاسل', 'ركن قهوة', 'غرفة حارس', 'غرفة ألعاب'].map((t, i) => line(i + 1, t, one));
    const rooms = [...plain, line(30, 'حديقة'), line(31, 'غرفتا نوم في الدور الأول', {...one, value: 2}), line(32, 'غرفة نوم رئيسية: 5 × 6 م من الداخل', {change: ['drop'], state: undefined}), line(33, 'مصعد'), line(34, 'مواقف سيارات: 3', {...one, value: 3}), line(35, 'مسبح')];
    const facts = [{title: 'الأرض والموقع', lines: [line(40, 'أرض 25 × 30 م')]}, {title: 'الغرف والعناصر', lines: rooms}];
    const folded = L.foldList(L.listView({base: {facts, questions: []}, facts}).groups), shown = folded.groups.find(g => g.kind === 'rooms').lines.map(l => l.text);
    assert.deepEqual(shown.filter(t => !plain.some(p => p.text === t)), ['حديقة', 'غرفتا نوم في الدور الأول', 'غرفة نوم رئيسية: 5 × 6 م من الداخل', 'مصعد', 'مواقف سيارات: 3', 'مسبح']);
    assert.ok(shown.length <= 16 && folded.hidden >= 3, String(shown)); assert.equal(shown[0], 'صالة', 'and the rest as he told it');
  }],
  ['However many rooms have a size, the lift, the pool, the parking and the bedrooms are among what he sees', () => {
    const line = (n, text, more = {}) => ({n, text, quote: 'ق' + n, change: ['drop', 'state'], state: 'asked', ...more});
    const sized = Array.from({length: 14}, (_, i) => line(i + 1, 'مخزن: ' + (i + 2) + ' × 4 م من الداخل', {change: ['drop'], state: undefined}));
    const his = ['4 غرف نوم في الدور الأول', 'مصعدان', 'مسبح في السطح', 'موقف سيارة واحد'], facts = [{title: 'الغرف والعناصر', lines: [...sized, line(20, 'حديقة'), ...his.map((t, i) => line(30 + i, t))]}];
    const {groups: [rooms], hidden} = L.foldList(L.listView({base: {facts, questions: []}, facts}).groups), shown = rooms.lines.map(l => l.text);
    assert.deepEqual(shown.filter(t => !t.startsWith('مخزن')), his); assert.ok(shown.length > 8 && hidden >= 3, String(shown));
  }],
  ['No button hides one line or two', () => {
    const groups = [{title: 'أ', kind: 'rooms', lines: Array.from({length: 19}, (_, i) => ({key: String(i)}))}];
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
    assert.deepEqual(c.flow.gone, ['«4 غرف نوم في الدور الأول»: صحّحته إلى 5', 'جوابك «لكل غرفة» عن: كتبتَ «ولكل غرفة حمام». هل هذا لكل غرفة أم للمبنى كله؟'], 'and what had no line there is told by name');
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
  ['He completes his description: every change and answer goes to the line that says the same, whatever its number', async () => {
    const server = new Reader({books: {[HOME]: home, [MORE]: again}}), a = await opened(server);
    a.flow.change(1, {value: 1}); await a.pass(0); a.flow.answer(6, 'n1'); await a.pass(0);
    a.flow.change(5, {value: 3}); a.flow.change(8, {state: 'ruled_out'}); a.flow.change(4, {drop: true}); a.flow.answer(7, 'room'); await a.pass(0); a.flow.stop();
    const b = at(server, {world: a.world, text: MORE}); b.flow.start(); await b.pass(4000);
    assert.equal(b.flow.phase, 'list'); assert.deepEqual(b.flow.gone, []); assert.equal(b.flow.note, L.TEXT.redo);
    assert.deepEqual([b.flow.command().answers, b.flow.command().changes], [{9: 'n4', 10: 'room'}, {4: {value: 1}, 7: {drop: true}, 8: {value: 3}, 11: {state: 'ruled_out'}}]);
    assert.equal(b.line(8).text, '3 مطابخ في الدور الأرضي'); assert.equal(b.line(8).mark, 'صحّحته إلى 3'); assert.equal(b.line(7).dropped, true); assert.ok(b.texts().includes('حمام لكل غرفة'));
    assert.deepEqual(b.flow.view().questions.map(q => [q.n, q.answer]), [[10, 'room'], [9, 'n4']], 'the question his change raised stays with his answer');
    assert.deepEqual(server.refusals, []);
  }],
  ['What he corrected of words he then wrote otherwise, or of another place, is told by name and never guessed', async () => {
    const edit = line => {
      Object.assign(line(5), {quote: 'ومطبخ', count: [1, 1, 6]});                       // he corrected it in his words
      line(3).say = () => 'مجلس رجال في الدور الأول';                                    // the same words, another floor
      line(7).ask = {...line(7).ask, text: 'كتبتَ «ولكل غرفة حمام». كم حمامًا تريد؟'};   // another question
    };
    const server = new Reader({books: {[HOME]: home, [MORE]: () => again(0, edit)}}), a = await opened(server);
    a.flow.change(5, {value: 3}); a.flow.change(3, {state: 'ruled_out'}); a.flow.change(4, {drop: true}); a.flow.answer(7, 'room'); a.flow.change(6, {value: 5}); await a.pass(0); a.flow.stop();
    const b = at(server, {world: a.world, text: MORE}); b.flow.start(); await b.pass(4000);
    assert.deepEqual([b.flow.command().answers, b.flow.command().changes], [{}, {4: {drop: true}, 6: {value: 5}}]);
    assert.deepEqual(b.flow.gone, ['«مجلس رجال في الدور الأرضي»: قلتَ: لا أريده', '«مطبخان في الدور الأرضي»: صحّحته إلى 3', 'جوابك «لكل غرفة» عن: كتبتَ «ولكل غرفة حمام». هل هذا لكل غرفة أم للمبنى كله؟']);
    assert.equal(b.flow.note, L.TEXT.reread);
    b.flow.change(8, {state: 'ruled_out'}); await b.pass(0); assert.equal(b.flow.gone.length, 3, 'still told while he mends the list');
    b.flow.stop(); const c = at(server, {world: a.world, text: MORE}); c.flow.start(); await c.pass(0); assert.equal(c.flow.gone.length, 3);
    c.flow.seen(); assert.deepEqual(c.flow.gone, []);
  }],
  ['Two lines that read alike keep their order; one more or one fewer of them, and his change is told and not guessed', async () => {
    const two = b => {b.lines.push({n: 20, group: 'rooms', say: () => 'محل', quote: 'محل', not: 'بلا محل'}, {n: 21, group: 'rooms', say: () => 'محل', quote: 'محل', not: 'بلا محل'}); return b;};
    const one = b => {b.lines.pop(); return b;};
    for (const [book, changes, gone] of [[() => two(again(3)), {21: {drop: true}}, 0], [() => one(two(home())), {}, 1]]) {
      const server = new Reader({books: {[HOME]: () => two(home()), [MORE]: book}}), a = await opened(server);
      a.flow.change(21, {drop: true}); await a.pass(0); a.flow.stop();
      const b = at(server, {world: a.world, text: MORE}); b.flow.start(); await b.pass(4000);
      assert.deepEqual([b.flow.command().changes, b.flow.gone.length], [changes, gone]);
    }
  }],
  ['Words changed again before the new reading came: what he changed waits for the one that comes', async () => {
    const server = new Reader({books: {[HOME]: home, [MORE]: again}}), a = await opened(server); a.flow.change(5, {value: 3}); await a.pass(0); a.flow.stop();
    server.held = true; const b = at(server, {world: a.world, text: LONG}); b.flow.start(); await b.pass(2000); b.flow.stop();
    server.held = false; const c = at(server, {world: a.world, text: MORE}); c.flow.start(); await c.pass(9000);
    assert.deepEqual([c.flow.phase, c.flow.command().changes, c.flow.gone], ['list', {8: {value: 3}}, []]);
  }],
  ['The new words can not be read: what he changed is named before he starts without it, and is there on the next try', async () => {
    const server = new Reader({books: {[HOME]: home, [MORE]: again}}), a = await opened(server); a.flow.change(5, {value: 3}); await a.pass(0); a.flow.stop();
    server.fails = ['ACS_TIMEOUT', 'تعذّرت قراءة وصفك آليًا الآن: لم يصل الرد في وقته.'];
    const b = at(server, {world: a.world, text: MORE}); b.flow.start(); await b.pass(4000);
    assert.deepEqual([b.flow.phase, b.flow.command(), b.flow.gone], ['failed', null, ['«مطبخان في الدور الأرضي»: صحّحته إلى 3']]);
    server.fails = null; b.flow.retry(); await b.pass(4000);
    assert.deepEqual([b.flow.phase, b.flow.command().changes, b.flow.gone], ['list', {8: {value: 3}}, []]);
  }],
  ['Several changes the server does not take at once are named, each of them', async () => {
    const server = new Reader(), c = await opened(server);
    server.down = true; c.flow.change(6, {value: 5}); c.flow.change(2, {value: 9}); await c.pass(0); server.down = false; await c.pass(L.AGAIN_MS + 100);
    assert.deepEqual([c.flow.command().changes, c.flow.gone], [{}, ['«أرض 20 × 30 م»: صحّحته إلى 9', '«4 غرف نوم في الدور الأول»: صحّحته إلى 5']]);
  }],
  ['The page loaded again: the same words bring his list back as he left it, other words carry it over', async () => {
    const d = device();
    try {
      const server = new Reader({books: {[HOME]: home, [MORE]: again}}), a = await opened(server);
      a.flow.change(5, {value: 3}); a.flow.change(1, {value: 1}); await a.pass(0); a.flow.answer(6, 'n1'); await a.pass(0); a.flow.leave(7); a.flow.stop();
      assert.deepEqual([...d.held.keys()], ['acs_brief_reading:acs_local_project:user-1:p1'], 'under his account and project, as the draft of his description');
      L.forgetReadings();
      const b = at(server, {world: a.world}); b.flow.start(); await b.pass(4000);
      assert.deepEqual([b.flow.phase, b.flow.command().answers, b.flow.command().changes, b.flow.note, b.flow.gone], ['list', {6: 'n1'}, {1: {value: 1}, 5: {value: 3}}, '', []]);
      assert.equal(server.reads, 1, 'free: it was read before'); assert.deepEqual(b.flow.view().questions.map(q => [q.n, q.answer, q.left]), [[7, null, true], [6, 'n1', false]]);
      b.flow.stop(); L.forgetReadings();
      const c = at(server, {world: a.world, text: MORE}); c.flow.start(); await c.pass(4000);
      assert.deepEqual([c.flow.command().answers, c.flow.command().changes, c.flow.note], [{9: 'n4'}, {4: {value: 1}, 8: {value: 3}}, L.TEXT.redo]);
      c.flow.change(4, null); c.flow.change(8, null); await c.pass(0); assert.equal(d.held.size, 0, 'with nothing of his in the list, nothing is kept');
      assert.deepEqual(server.refusals, []);
    } finally {d.end();}
  }],
  ['The same reading said in other words by a newer server: its lines keep their numbers, and his changes their lines', async () => {
    const d = device();
    try {
      const server = new Reader({books: {[HOME]: home}}), a = await opened(server); a.flow.change(5, {value: 3}); a.flow.answer(7, 'room'); await a.pass(0); a.flow.stop();
      server.books[HOME] = () => again(0, line => {line(5).say = n => 'المطابخ في الدور الأرضي: ' + n; line(7).ask = {...line(7).ask, text: 'هل الحمام لكل غرفة؟'};}); L.forgetReadings();
      const b = at(server, {world: a.world}); b.flow.start(); await b.pass(4000);
      assert.deepEqual([b.flow.command().changes, b.flow.command().answers, b.flow.gone, b.line(5).text], [{5: {value: 3}}, {7: 'room'}, [], 'المطابخ في الدور الأرضي: 3']);
      // and an answer that is no longer offered is told, never sent to be refused
      b.flow.stop(); server.books[HOME] = () => again(0, line => {line(7).ask = {...line(7).ask, choices: [{code: 'yes', text: 'نعم'}, {code: 'no', text: 'لا'}]};}); L.forgetReadings();
      const c = at(server, {world: a.world}); c.flow.start(); await c.pass(4000);
      assert.deepEqual([c.flow.command().answers, c.flow.gone.length], [{}, 1]); assert.deepEqual(server.refusals, []);
    } finally {d.end();}
  }],
  ['A change brought over that the server then refuses is named, even when it is the only one', async () => {
    const server = new Reader({books: {[HOME]: home, [MORE]: again}}), a = await opened(server); a.flow.change(5, {value: 3}); await a.pass(0); a.flow.stop();
    const answer = server.answer.bind(server); server.answer = sent => {if (Object.keys(sent.reading.changes).length) sent.reading.changes = {999: {drop: true}}; return answer(sent);};
    const b = at(server, {world: a.world, text: MORE}); b.flow.start(); await b.pass(4000);
    assert.deepEqual([b.flow.command().changes, b.flow.gone], [{}, ['«مطبخان في الدور الأرضي»: صحّحته إلى 3']]);
  }],
  ['Closed before his last press was sent: opened again, the list says it', async () => {
    const server = new Reader(), a = await opened(server); a.flow.change(6, {value: 5}, true); a.flow.stop(); await a.pass(2000);
    const b = at(server, {world: a.world}); b.flow.start(); await b.pass(0);
    assert.equal(b.line(6).text, '5 غرف نوم في الدور الأول'); assert.deepEqual(b.flow.command().changes, {6: {value: 5}});
  }],
  ['What is kept is his alone: gone with his sign-out, never read or written for another account', async () => {
    const d = device();
    try {
      const server = new Reader(), a = await opened(server); a.flow.change(5, {value: 3}); await a.pass(0);
      // He signs out on another tab while this one still waits for an answer: the account's keys are cleared, and none comes back.
      a.flow.change(5, {value: 4}); d.held.clear(); d.who = null; await a.pass(0); a.flow.change(5, {value: 5}); await a.pass(1000); a.flow.stop();
      assert.equal(d.held.size, 0);
      // Another person on the same page: nothing of the first, whatever the project is called.
      d.who = 'acs_local_project:user-2:p1';
      const b = at(server, {world: a.world}); b.flow.start(); await b.pass(4000); assert.deepEqual(b.flow.command().changes, {});
      a.flow.change(5, {value: 6}); await a.pass(1000); assert.equal(d.held.size, 0, 'a list of the first person is not written under the second');
      // One who never signed out left his list on the device: it goes as soon as another person opens his own.
      d.held.set('acs_brief_reading:acs_local_project:user-1:p9', '{}'); d.held.set('acs_brief_reading:acs_local_project:user-2:p9', '{}'); d.held.set('acs_brief_draft:acs_local_project:user-1:p9', '{}');
      L.forgetReadings(); at(server, {world: a.world});
      assert.deepEqual([...d.held.keys()], ['acs_brief_reading:acs_local_project:user-2:p9', 'acs_brief_draft:acs_local_project:user-1:p9']);
      // What is there and can not be read is no list, and stops nothing.
      for (const broken of ['{', '{}', '{"base":{"facts":3}}', '[]']) {
        L.forgetReadings(); d.held.set('acs_brief_reading:acs_local_project:user-2:p1', broken);
        const c = at(server, {world: a.world}); c.flow.start(); await c.pass(4000); assert.equal(c.flow.phase, 'list', broken); c.flow.stop();
      }
    } finally {d.end();}
  }],
  // ── out of date ──
  ['A building of a type closed for now is told with the reading, before any list', async () => {
    const message = 'فهمنا من وصفك أنك تطلب تصميم عيادة، وهذا النوع غير متاح في الفترة التجريبية بعد.';
    const words = 'زوجتي طبيبة جلدية وتبغى مكانًا لها من دورين، أربع غرف كشف وانتظار.';
    L.forgetReadings();
    const c = at(new Reader({books: {[words]: () => ({...home(), closed: message})}}), {text: words});
    c.flow.start(); await c.pass(3000);
    assert.deepEqual([c.flow.phase, c.flow.refused.code, c.flow.refused.message, c.flow.command()], ['refused', 'TRIAL_TYPE_CLOSED', message, null]);
    // Answered so on the list: refused the same way, and the question is open again for another answer.
    const kinds = [{code: 'clinic', text: 'عيادة'}, {code: 'office', text: 'مبنى مكاتب'}];
    const d = await opened(new Reader({books: {[HOME]: () => ({...home(), type: null, kinds, shut: {code: 'clinic', message}})}}));
    d.flow.answer(0, 'clinic'); await d.pass(1000);
    assert.deepEqual([d.flow.phase, d.flow.refused.message], ['refused', message]);
    const again = at(d.server || new Reader({books: {[HOME]: () => ({...home(), type: null, kinds})}}), {world: d.world});
    again.flow.start(); await again.pass(1000);
    assert.deepEqual([again.flow.phase, again.flow.command().answers, again.flow.view().questions.find(q => q.n === 0).answer], ['list', {}, null]);
  }],
  ['A start refused as out of date is read again and said; twice in a row, he starts as he wrote', async () => {
    const server = new Reader(), a = await opened(server); a.flow.change(6, {value: 5}); await a.pass(0); a.flow.stop();
    const stale = Object.assign(new Error('تغيّر وصفك بعد قراءته. نقرؤه من جديد قبل التصميم.'), {code: 'READING_STALE', status: 409});
    assert.equal(a.flow.stale(new Error('x')), false); assert.equal(a.flow.stale(stale), true);
    const b = at(server, {world: a.world}); b.flow.start(); assert.equal(b.flow.note, stale.message); await b.pass(3000);
    assert.equal(b.flow.phase, 'list'); assert.equal(b.flow.note, L.TEXT.redo); assert.deepEqual(b.flow.command().changes, {6: {value: 5}}, 'his change is in the new list');
    b.flow.stop(); assert.equal(b.flow.stale(stale), true);
    const c = at(server, {world: a.world}); c.flow.start(); await c.pass(1000);
    assert.deepEqual([c.flow.phase, c.flow.why, c.flow.command(), c.flow.gone], ['failed', L.TEXT.staleWhy, null, ['«4 غرف نوم في الدور الأول»: صحّحته إلى 5']]);
    c.flow.retry(); await c.pass(3000); assert.equal(c.flow.phase, 'list');
  }],
  ['A list that is out of date while he corrects it is read again in place', async () => {
    const server = new Reader(), c = await opened(server);
    server.stale = 1; c.flow.change(6, {value: 5}); await c.pass(4000);
    assert.equal(c.flow.phase, 'list'); assert.equal(c.flow.note, L.TEXT.redo); assert.deepEqual(c.flow.command().changes, {6: {value: 5}});
    assert.equal(c.line(6).text, '5 غرف نوم في الدور الأول', 'and the new list is told of it by itself');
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
