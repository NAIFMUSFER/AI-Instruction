import test from 'node:test';
import assert from 'node:assert/strict';

const {
  buildSemanticLockCommand,
  collectSemanticLockTargets,
  lockScopesForTarget,
  selectorKey,
  toggleSemanticSelector,
  semanticWorkspaceChanged,
} = await import('../../public/app/ui/connected-semantic-locks.mjs');

test('native revision and busy transitions refresh locks without observing the lock panel itself', () => {
  assert.equal(semanticWorkspaceChanged([{type:'childList',target:{id:'cwRevision'}}]),true);
  assert.equal(semanticWorkspaceChanged([{type:'attributes',attributeName:'aria-busy',target:{id:'designWorkspace'}}]),true);
  assert.equal(semanticWorkspaceChanged([{type:'childList',target:{id:'cwSemanticLockTarget'}}]),false);
  assert.equal(semanticWorkspaceChanged([{type:'childList',target:{id:'cwSemanticLockStatus'}}]),false);
  assert.equal(semanticWorkspaceChanged([{type:'attributes',attributeName:'aria-current',target:{id:'designWorkspace'}}]),false);
});

const rack = {kind:'element', template:'ground', room_id:'storage', collection:'racks', element_id:'rack_a'};
const dock = {kind:'element', template:'ground', room_id:'receiving', collection:'docks', element_id:'dock_n1'};
const lane = {kind:'element', template:'ground', room_id:'storage', collection:'lanes', element_id:'aisle_main'};
const station = {kind:'element', template:'ground', room_id:'staging', collection:'stations', element_id:'station_1'};
const lift = {kind:'element', template:'ground', room_id:'core', collection:'objects', element_id:'lift_1'};

function packet() {
  const map = [
    {source:{kind:'space', level_index:0, template:'ground', room_id:'storage'}},
    {source:{...rack, level_index:0}},
    {source:{...dock, level_index:0}},
    {source:{...lane, level_index:0}},
    {source:{...lift, level_index:0}},
    {source:{kind:'element', level_index:0, template:'ground', room_id:'storage', collection:'unsupported', element_id:'bad'}},
    {source:{kind:'element', level_index:0, template:'ground', room_id:'storage', collection:'racks', element_id:''}},
  ];
  return {
    projections:[
      {level_index:0, source_map:map},
      // Repeated template on another level must not create a second semantic selector.
      {level_index:1, source_map:map.map(row => ({source:{...row.source, level_index:1}}))},
    ],
    locks:{semantic:[{kind:'site'}, {...rack, properties:['x','z']}]},
  };
}

test('nested lock targets come only from stable canonical provenance identities', () => {
  const targets = collectSemanticLockTargets(packet());
  assert.deepEqual(targets.map(selectorKey), [dock, lane, lift, rack].map(selectorKey).sort());
  assert.ok(targets.every(row => row.kind === 'element'));
  assert.equal(new Set(targets.map(selectorKey)).size, 4);
});

test('selector keys cannot alias two canonical identities that contain delimiters', () => {
  // Server stable ids are bounded strings, not a delimiter-restricted grammar.
  // These are distinct canonical selectors and must remain distinct in the UI Map.
  const first = {kind:'element', template:'ground|west', room_id:'storage', collection:'racks', element_id:'rack_a'};
  const second = {kind:'element', template:'ground', room_id:'west|storage', collection:'racks', element_id:'rack_a'};
  assert.notDeepEqual(first, second);
  assert.notEqual(selectorKey(first), selectorKey(second));

  const targets = collectSemanticLockTargets({
    projections:[{source_map:[{source:first}, {source:second}]}],
    locks:{semantic:[]},
  });
  assert.equal(targets.length, 2);
});

test('UI selector bounds exactly match the server 120-character stable-id contract', () => {
  const tooLong = {
    kind:'element', template:'ground', room_id:'storage', collection:'racks',
    element_id:'r'.repeat(121),
  };
  assert.equal(selectorKey(tooLong), '');
  assert.deepEqual(collectSemanticLockTargets({
    projections:[{source_map:[{source:tooLong}]}], locks:{semantic:[]},
  }), []);
});

test('selective property selectors remain distinct and normalize property order', () => {
  const position = {...rack, properties:['z','x']};
  const dimensions = {...rack, properties:['w','d']};
  assert.notEqual(selectorKey(position), selectorKey(dimensions));
  assert.equal(selectorKey(position), selectorKey({...rack, properties:['x','z']}));
  assert.equal(selectorKey(dimensions), selectorKey({...rack, properties:['d','w']}));
  assert.equal(selectorKey({...rack, properties:[]}), '');
  assert.equal(selectorKey({...rack, properties:['__unknown__']}), '');
});

test('connected UI exposes only conservative measured property scopes by collection', () => {
  assert.deepEqual(lockScopesForTarget(rack).map(scope => [scope.id, scope.properties]), [
    ['whole', null], ['position', ['x','z']], ['dimensions', ['d','w']],
    ['orientation', ['dir']], ['type', ['kind']],
  ]);
  assert.deepEqual(lockScopesForTarget(dock).map(scope => [scope.id, scope.properties]), [
    ['whole', null], ['position', ['edge','offset']],
  ]);
  assert.deepEqual(lockScopesForTarget(lane).map(scope => [scope.id, scope.properties]), [
    ['whole', null], ['position', ['x','z']], ['dimensions', ['d','w']],
    ['orientation', ['dir']], ['type', ['kind']],
  ]);
  assert.deepEqual(lockScopesForTarget(station).map(scope => [scope.id, scope.properties]), [
    ['whole', null], ['position', ['x','z']], ['orientation', ['dir']], ['type', ['kind']],
  ]);
  assert.deepEqual(lockScopesForTarget(lift).map(scope => [scope.id, scope.properties]), [
    ['whole', null], ['position', ['x','z']],
  ]);
});

test('toggling one nested lock preserves every unrelated server-held selector', () => {
  const current = [{kind:'site'}, {kind:'room', template:'ground', room_id:'office'}, rack, dock];
  const afterAdd = toggleSemanticSelector(current, lane, true);
  assert.deepEqual(afterAdd.map(selectorKey), [...current, lane].map(selectorKey).sort());
  assert.deepEqual(toggleSemanticSelector(afterAdd, lane, true), afterAdd);

  const afterRemove = toggleSemanticSelector(afterAdd, rack, false);
  assert.equal(afterRemove.some(row => selectorKey(row) === selectorKey(rack)), false);
  assert.equal(afterRemove.some(row => selectorKey(row) === selectorKey(dock)), true);
  assert.equal(afterRemove.some(row => selectorKey(row) === selectorKey({kind:'site'})), true);
  assert.equal(afterRemove.some(row => selectorKey(row) === selectorKey({kind:'room', template:'ground', room_id:'office'})), true);
});

test('selective scopes coexist, whole-element scope subsumes them, and narrowing is explicit', () => {
  const position = {...rack, properties:['x','z']};
  const dimensions = {...rack, properties:['w','d']};
  const orientation = {...rack, properties:['dir']};
  const type = {...rack, properties:['kind']};
  let selectors = toggleSemanticSelector([dock], position, true);
  selectors = toggleSemanticSelector(selectors, dimensions, true);
  selectors = toggleSemanticSelector(selectors, orientation, true);
  selectors = toggleSemanticSelector(selectors, type, true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(position)), true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(dimensions)), true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(orientation)), true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(type)), true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(dock)), true);

  selectors = toggleSemanticSelector(selectors, rack, true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(rack)), true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(position)), false);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(dimensions)), false);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(orientation)), false);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(type)), false);

  selectors = toggleSemanticSelector(selectors, orientation, true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(rack)), false);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(orientation)), true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(dock)), true);
});

test('lock command is stale-head-bound and contains no client authority fields', () => {
  const current = [{kind:'site'}, rack];
  const command = buildSemanticLockCommand({
    currentSelectors: current,
    target: dock,
    locked: true,
    expectedHead: 'rev-head-7',
  });
  assert.deepEqual(Object.keys(command).sort(), ['action','expected_head','note','selectors']);
  assert.equal(command.action, 'replace_semantic_locks');
  assert.equal(command.expected_head, 'rev-head-7');
  assert.equal(command.selectors.some(row => selectorKey(row) === selectorKey(dock)), true);
  assert.match(command.note, /dock_n1/);
  for (const forbidden of ['actor_id','actor_label','project_id','model','building','semantic_lock_manifest']) {
    assert.equal(Object.hasOwn(command, forbidden), false, forbidden);
  }
});

test('selective lock command preserves the exact server-supported property scope', () => {
  const position = {...dock, properties:['offset','edge']};
  const command = buildSemanticLockCommand({
    currentSelectors: [{kind:'site'}, {...rack, properties:['x','z']}],
    target: position,
    locked: true,
    expectedHead: 'rev-head-8',
  });
  const saved = command.selectors.find(row => selectorKey(row) === selectorKey(position));
  assert.deepEqual(saved, {...dock, properties:['edge','offset']});
  assert.equal(command.selectors.some(row => selectorKey(row) === selectorKey({...rack, properties:['x','z']})), true);
  assert.match(command.note, /properties edge,offset/);
});

test('warehouse orientation and type lock commands remain exact and independent', () => {
  const orientation = {...rack, properties:['dir']};
  const type = {...rack, properties:['kind']};
  let selectors = toggleSemanticSelector([{kind:'site'}], orientation, true);
  selectors = toggleSemanticSelector(selectors, type, true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(orientation)), true);
  assert.equal(selectors.some(row => selectorKey(row) === selectorKey(type)), true);

  const command = buildSemanticLockCommand({
    currentSelectors: selectors,
    target: orientation,
    locked: false,
    expectedHead: 'rev-head-9',
  });
  assert.equal(command.selectors.some(row => selectorKey(row) === selectorKey(orientation)), false);
  assert.equal(command.selectors.some(row => selectorKey(row) === selectorKey(type)), true);
  assert.match(command.note, /properties dir/);
});

// Audit 25 Dec 2026 (page_ui2#3): the panel draws itself again a quarter of a second after a refused
// lock, and its usual line took the place of the reason. A refusal stands until he chooses another
// thing or presses again. Here on a small DOM; the page itself is test_member_page_state_browser.cjs.
test('the reason of a refused lock stays on the panel until he chooses something else', async () => {
  const saved = {document: globalThis.document, window: globalThis.window};
  const nodes = new Map(), revision = {value: 'plan_test'};
  class Node {
    constructor(tag) { Object.assign(this, {tag, children: [], listeners: {}, attributes: {}, own: '', chosen: '', disabled: false}); const has = new Set();
      this.classList = {toggle: (name, on) => { if (on) has.add(name); else has.delete(name); }, contains: name => has.has(name)}; }
    get isConnected() { return true; }
    get textContent() { return this.own; } set textContent(v) { this.own = String(v); }
    // A select keeps a value only while one of its options has it.
    get value() { return this.tag !== 'select' ? this.chosen : this.children.some(o => o.value === this.chosen) ? this.chosen : this.children[0]?.value || ''; }
    set value(v) { this.chosen = v; }
    append(...kids) { this.children.push(...kids); for (const kid of kids) if (kid.id) nodes.set(kid.id, kid); }
    replaceChildren(...kids) { this.children = kids; }
    setAttribute(k, v) { this.attributes[k] = v; } getAttribute(k) { return this.attributes[k] ?? null; }
    addEventListener(kind, fn) { (this.listeners[kind] ||= []).push(fn); }
    fire(kind) { for (const fn of this.listeners[kind] || []) fn({target: this}); }
  }
  nodes.set('cwReviewContent', new Node('div')); nodes.set('cwRevision', revision);
  const {createHash} = await import('node:crypto');
  const door = {kind:'element', level_index:0, template:'g', room_id:'r', collection:'doors', element_id:'d1'}, room = {kind:'space', level_index:0, template:'g', room_id:'r'};
  const review = {schema:'acs.plan-review-view/1.0', read_only:true, revision:{id:'plan_test', version:1, model_hash:'a'.repeat(64), content_hash:'b'.repeat(64)},
    review:{revision_id:'plan_test', model_hash:'a'.repeat(64), content_hash:'b'.repeat(64), scopes:{program:'PASS'}, issues:[]}, scorecard:{metrics:{storage_capacity:null}}, requirements:[], locks:{rooms:[], semantic:[]},
    projections:[{scope:'SPACE_BOUNDARIES_ONLY', units:'m', revision_id:'plan_test', model_hash:'a'.repeat(64), level_index:0, site:{w:30, d:30},
      source_map:[{source_id:'s1', source:room, requirement_refs:[]}, {source_id:'s2', source:door, requirement_refs:[]}, {source_id:'s3', source:{...door, element_id:'d2'}, requirement_refs:[]}],
      primitives:[{source_id:'s1', source:room, requirement_refs:[], rect_xz_m:[0, 0, 30, 30], space_rect_area_m2:900, label:'المجلس'}]}]};
  const raw = JSON.stringify(review), packet = {schema:'acs.plan-review-file/1.0', payload_json:raw, payload_sha256:createHash('sha256').update(raw).digest('hex')};
  const why = 'القفل لم يُحفظ: وصل تعديل أحدث لهذا المشروع.', sent = [];
  let refused = true;
  globalThis.document = {createElement: tag => new Node(tag), getElementById: id => nodes.get(id) || null, addEventListener() {}};
  globalThis.window = {ACS: {projectId: 'p1'}, ACS_AUTH: {freshSession: async () => ({access_token: 't'}),
    acsFetchJSON: async (url, body) => { if (!url.endsWith('/plan/commands')) return {head: 'plan_test', revision_id: 'plan_test', review_packet: packet};
      sent.push(body); if (refused) throw new Error(why); return {}; }}};
  const until = async (ready, what) => { for (let i = 0; i < 200 && !ready(); i++) await new Promise(r => setTimeout(r, 10)); assert.ok(ready(), what); };
  try {
    await import('../../public/app/ui/connected-semantic-locks.mjs?panel');
    const toggle = () => nodes.get('cwSemanticLockToggle'), line = () => nodes.get('cwSemanticLockStatus');
    await until(() => toggle() && !toggle().disabled, 'the panel is ready');
    const usual = line().textContent; assert.match(usual, /^الأقفال المحفوظة في النسخة الحالية: 0/);
    toggle().fire('click');
    await until(() => line().textContent === why, 'the reason is said');
    await new Promise(r => setTimeout(r, 450));   // the panel has read the plan again and drawn itself
    assert.equal(toggle().disabled, false, 'drawn again');
    assert.equal(line().textContent, why); assert.equal(line().getAttribute('role'), 'alert'); assert.equal(line().classList.contains('cw-lock-refused'), true);
    // Another door is another question; a press that is taken leaves no reason behind.
    const select = nodes.get('cwSemanticLockTarget');
    select.value = select.children[1].value; select.fire('change');
    assert.equal(line().textContent, usual); assert.equal(line().getAttribute('role'), 'status'); assert.equal(line().classList.contains('cw-lock-refused'), false);
    toggle().fire('click'); await until(() => line().textContent === why, 'refused again');
    refused = false; await until(() => !toggle().disabled, 'ready'); toggle().fire('click');
    await until(() => sent.length === 3 && line().textContent !== why, 'the reason goes with the next press');
    await new Promise(r => setTimeout(r, 400));
    assert.notEqual(line().textContent, why);
  } finally { Object.assign(globalThis, saved); }
});
