/* Guest room card: tapping a room keeps the building on screen and shows what
   an owner asks first (name, floor, area, dimensions). The engineering
   inspector is one explicit button away («تفاصيل هندسية»). Presentation only:
   nothing here writes to the model. */
import { guestRoomFacts, openGuestFloorPlan, renderGuestFloorSVG } from './guest-floor-plan.mjs';

export function installGuestRoomCard(A) {
  const card = document.createElement('section');
  card.id = 'guestRoomCard';
  card.hidden = true;
  card.setAttribute('aria-labelledby', 'guestRoomName');
  card.innerHTML = `
    <header><h2 id="guestRoomName"></h2>
      <button id="guestRoomClose" type="button" aria-label="إغلاق بطاقة الغرفة">✕</button></header>
    <p id="guestRoomWhere"></p>
    <dl>
      <div><dt>المساحة</dt><dd id="guestRoomArea"></dd></div>
      <div><dt>الأبعاد</dt><dd id="guestRoomSize" dir="rtl"></dd></div>
    </dl>
    <p id="guestRoomBasis"></p>
    <div id="guestRoomColours"></div>
    <div class="guest-room-actions">
      <button id="guestRoomPlan" type="button" aria-haspopup="dialog">افتحها في المخطط</button>
      <button id="guestRoomDetails" type="button">تفاصيل هندسية</button>
    </div>`;
  document.body.append(card);
  const $ = id => card.querySelector('#' + id);
  let current = null;
  const frame=()=>A.guestSqueeze?.(!card.hidden&&innerWidth<=820&&card.offsetHeight?card.getBoundingClientRect().top:null,true);
  const sizeWatch=typeof ResizeObserver==='function'?new ResizeObserver(frame):null;
  const hide=()=>{
    sizeWatch?.disconnect();
    card.hidden=true;
    frame();
    $('guestRoomColours').replaceChildren();
  };

  function close() {
    if (card.hidden) return;
    hide();
    current?.clearHighlight?.();
    current = null;
  }
  function show(selection, {mesh = null, clearHighlight = null, openInspector = null} = {}) {
    let facts = null;
    try { facts = guestRoomFacts(A, selection.level_index, selection.room_id); } catch {}
    if (!facts) return false;
    if (current && current.clearHighlight !== clearHighlight) current.clearHighlight?.();
    current = {selection, facts, clearHighlight, openInspector};
    $('guestRoomName').textContent = facts.name;
    $('guestRoomWhere').textContent = [facts.unit, facts.floor].filter(Boolean).join(' · ');
    $('guestRoomArea').textContent = facts.area;
    $('guestRoomSize').textContent = facts.size;
    $('guestRoomBasis').textContent = facts.basis;
    $('guestRoomColours').replaceChildren(...(A.quickColourControls?.(mesh) || []));
    $('guestRoomDetails').hidden = typeof openInspector !== 'function';
    card.hidden = false;
    card.scrollTop = 0;
    frame();sizeWatch?.observe(card);
    const live = document.getElementById('acsLiveRegion');
    if (live) live.textContent = `اخترت ${facts.name} في ${facts.floor}: ${facts.area}.`;
    return true;
  }
  $('guestRoomClose').addEventListener('click', close);
  $('guestRoomPlan').addEventListener('click', () => {
    if (!current) return;
    try { openGuestFloorPlan(A, current.facts.levelIndex, current.facts.spaceId || ''); } catch {}
  });
  $('guestRoomDetails').addEventListener('click', async () => {
    const source = current;
    if (!source?.openInspector) return;
    const button = $('guestRoomDetails');
    button.disabled = true;
    try {
      if (await source.openInspector() === false) throw new Error('Inspector unavailable');
      if (current === source) close();
    } catch {
      if (current === source) {
        $('guestRoomWhere').textContent = 'تعذّر فتح التفاصيل. يمكنك فتح الغرفة في المخطط أو إعادة المحاولة.';
      }
    } finally { button.disabled = false; }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !card.hidden && !document.querySelector('dialog[open]')) close();
  });
  installInspectionPlan(A);
  A.guestRoomCard = {show, close, retire: close, element: card};
  return A.guestRoomCard;
}

// The workspace owns a separate authoring project. Derive the sheet from the same
// revision as the fields and use the physical level even for repeated floor templates.
function installInspectionPlan(A) {
  const byId = id => document.getElementById(id);
  const root = byId('acsWorkspace'), host = byId('wsViewHost'), fields = byId('wsInsp');
  if (!root || !host || !fields || typeof MutationObserver === 'undefined') return;
  const pane = byId('wsInspPane'), tree = byId('wsTreePane');
  const node = (tag, text, className) => {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    if (className) el.className = className;
    if (tag === 'button') el.type = 'button';
    return el;
  };
  const tools = node('div', '', 'inspection-tools');
  const roomChoice = node('select'), zoom = node('button', '', 'ws-btn');
  const inspect = node('button', '', 'ws-btn inspection-fields');
  const title = node('strong'), summary = node('div', '', 'inspection-summary');
  const caption = node('div', '', 'inspection-caption');
  const drawing = node('div', '', 'inspection-drawing');
  summary.setAttribute('role','status');
  tools.append(roomChoice, zoom, inspect);
  const dismiss = node('button', '✕', 'ws-btn inspection-dismiss');
  pane.prepend(dismiss);
  dismiss.onclick = () => { pane.classList.remove('on'); inspect.focus(); };
  inspect.onclick = () => { pane.classList.add('on'); dismiss.focus(); };
  const hideDrawers = () => { pane.classList.remove('on'); tree.classList.remove('on'); };
  let entries = [], level, sheet, focused, fullBox;
  function choose(id) {
    const target = entries.find(item => item.id === id);
    if (target) { A.workspace.select(target.space_id, level.index); fields.scrollTop = 0; }
  }
  roomChoice.onchange = () => choose(roomChoice.value);
  drawing.onclick = e => choose(e.target.closest('[data-room-key]')?.getAttribute('data-room-key'));
  const text = (ar,en) => root.lang === 'en' ? en : ar;
  // The inspector's derived space.area_m2 is the model rectangle. Show
  // the card's clear measurement beside it without rewriting any field.
  function showAreaBasis(facts) {
    const area=fields.querySelector('[data-ws-field="space.area_m2"]');
    if(!area)return;
    fields.querySelector('[data-area-basis]')?.remove();
    if(!facts)return;
    const block=node('div');
    Object.assign(block.style,{padding:'8px',marginTop:'5px',lineHeight:'1.75',fontSize:'13px',
      border:'1px solid var(--ws-line)',borderRadius:'8px',background:'var(--ws-bg)'});
    block.dataset.areaBasis='rectangle';
    const rectangle=text('مستطيل النموذج','Model rectangle');
    const basis=facts.hasClearSize?text('مستطيل محاور الجدران','Wall centreline rectangle'):rectangle;
    const measurement=value=>root.lang==='en'?value.replace('م','m'):value;
    const detail=(name,values)=>{
      const row=node('div',name+' · ');
      const metric=value=>{const part=node('bdi',measurement(value));part.dir=root.lang==='en'?'ltr':'rtl';return part;};
      row.append(metric(values.size),' · ',metric(values.area));block.append(row);
    };
    detail(basis,facts.rectangle);
    if(facts.hasClearSize)detail(text('الصافي بين أوجه الجدران','Clear between wall faces'),facts);
    if(facts.shaped)block.append(node('div',text('المساحة الصافية تراعي شكل الجدار والأبعاد للمستطيل الأساسي.',
      'The clear area follows the wall profile. Dimensions describe the base rectangle.')));
    area.after(block);
  }
  function magnify(enabled) {
    if (!sheet) return;
    if (enabled && focused) {
      const {x,y,width,height} = focused.getBBox();
      const span = Math.max(width,height);
      const pad = Math.max(14, span * .18);
      sheet.setAttribute('viewBox', [x-pad,y-pad,width+2*pad,height+2*pad].join(' '));
    } else sheet.setAttribute('viewBox',fullBox);
    zoom.setAttribute('aria-pressed',String(enabled));
    zoom.textContent = enabled ? text('الدور كاملًا','Full floor') : text('تكبير الغرفة','Zoom to room');
  }
  zoom.onclick = () => magnify(zoom.getAttribute('aria-pressed') !== 'true');
  function refresh() {
    entries = []; sheet = focused = null;
    drawing.replaceChildren();
    if (!root.classList.contains('on')) {
      host.removeAttribute('data-revision');
      host.replaceChildren(); roomChoice.replaceChildren(); hideDrawers(); return;
    }
    try {
      const state = A.workspace.state(), project = state.project, model = project.model;
      const id = state.ui.selected_id, index = state.selectedLevel;
      const levels = model.levels.filter(l => model.floors?.[l.template]?.rooms?.length);
      // For a door/window/object the project tree identifies its owning room.
      function resolve(item) {
        if (item.node_id === id && (index == null || item.meta?.level_index === index)) return item.meta;
        for (const child of item.children || []) { const match = resolve(child); if (match) return match; }
      }
      const meta = id && state.tree?.root && resolve(state.tree.root);
      level = levels.find(l => l.index === (index ?? meta?.level_index)) ||
        levels.find(l => state.arch.spaces.some(r => r.level_index === l.index && r.space_id === id)) || levels[0];
      const packet = A.inspectionPlan(state, level.index);
      entries = packet.spaces.filter(s => s.boundary_basis === 'rectangle_edges' && s.w > 0 && s.d > 0);
      const selected = entries.find(s => s.space_id === id) ||
        entries.find(s => meta?.space_id && s.name === meta.space_id);
      const names = new Map(model.floors[level.template].rooms.map(r => [r.id,r.name || r.id]));
      const option = node('option', text('اختر غرفة','Choose room')); option.value = '';
      roomChoice.replaceChildren(option);
      for (const entry of entries) {
        const opt = node('option',names.get(entry.name) || entry.name);
        opt.value = entry.id; roomChoice.append(opt);
      }
      roomChoice.value = selected?.id || '';
      roomChoice.setAttribute('aria-label', text('الغرفة في المخطط','Room on plan'));
      const facts = selected && guestRoomFacts({exportModel:()=>model, floorPlan2D:()=>packet},level.index,selected.name);
      showAreaBasis(facts);
      const heading = text('مخطط الدور','Floor plan');
      title.textContent = facts ? [facts.name, facts.floor].join(' · ') : heading + ' ' + level.index;
      summary.textContent = facts ? [facts.size,facts.area,facts.basis].filter(Boolean).join(' · ')
        : text('اختر غرفة من المخطط أو القائمة لعرض أبعادها.','Choose a room on the plan or in the list.');
      caption.textContent = state.preview
        ? text('يعرض المخطط آخر نسخة محفوظة في مساحة العمل قبل التعديل المقترح.','The plan shows the revision before the proposed change.')
        : text('الذهبي للغرفة المحددة، والأزرق للنوافذ، والخط المتقطع للأبواب.','Gold marks the selected room, blue marks windows and dashed lines mark doors.');
      inspect.textContent = text('الخصائص','Properties');
      dismiss.setAttribute('aria-label', text('إغلاق الخصائص','Close properties'));
      byId('wsViewport').setAttribute('aria-label',heading);
      drawing.innerHTML = renderGuestFloorSVG(packet, model, {schedule:false,selected:selected?.id || ''});
      sheet = drawing.querySelector('svg');
      sheet.setAttribute('aria-label',title.textContent);
      sheet.removeAttribute('aria-labelledby');
      sheet.querySelector('title')?.removeAttribute('id');
      fullBox = sheet.getAttribute('viewBox');
      focused = [...sheet.querySelectorAll('[data-room-key]')].find(g => g.getAttribute('data-room-key') === selected?.id);
      if (focused) focused.classList.add('inspection-selected');
      zoom.disabled = !focused;
      if (host.firstChild !== title) host.replaceChildren(title, summary, tools, drawing, caption);
      host.dataset.revision = String(project.current_revision);
      magnify(false);
    } catch {
      entries = []; sheet = focused = null;
      host.removeAttribute('data-revision');
      host.replaceChildren(node('p',text('تعذّر رسم هذا الدور. اختر غرفة أخرى من شجرة المشروع أو ارجع إلى المجسّم.','Cannot draw this floor. Choose another room or return to the model.'),'ws-empty'),inspect);
    }
  }
  // The generated inspector rebuilds its fields on selection, edits, history and language changes.
  const watch = new MutationObserver(refresh);
  watch.observe(root,{attributes:true,attributeFilter:['class','lang']});
  watch.observe(fields,{childList:true});
}
