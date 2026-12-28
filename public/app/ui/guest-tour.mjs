// The visitor's tour of the rooms (owner 2026-12-05, after the reference video): one line of
// room names under the building. A name stands the view inside that room, as on walking in;
// the storey is chosen beside them, and «ليلاً» shows the rooms by lamplight. It moves the
// camera and the light only: nothing in the model changes.
import { floorLabel, spaceName } from '../core/plan-labels.mjs';
import { isRoofLevel } from '../core/roof.mjs';
import { liftRoom, stairRoom } from '../core/stairs.mjs';

// Ways through and ways up are passed through, not visited; roof decks are seen from outside.
const PASSAGE = new Set(['corridor','shared_corridor','hallway','passage','shaft','duct','riser','void','roof_deck','roof','mihrab']);
const SIDES = {N:'الشقة الشمالية',E:'الشقة الشرقية',S:'الشقة الجنوبية',W:'الشقة الغربية'};
const UNITS = {east:'الشقة الشرقية',west:'الشقة الغربية'};
// The same names as the visitor's floor plan (guest-floor-plan.mjs).
function unitName(building, unit) {
  const meta = building?.meta?.acs_apartment;
  const own = meta?.unit_labels?.[unit];
  const label = typeof own === 'string' && own.trim() && own.length <= 80 ? own.trim() : null;
  if (meta?.layout === 4 && meta.variant === 'west_core' && label) return label;
  return SIDES[meta?.unit_edges?.[unit]] || label || UNITS[unit] || null;
}
const MIN_SIDE = 1.2;   // guestFocus stands in no room narrower than this
// The order of a visit: the way in, the rooms people live in, then the wet and service rooms.
const ENTRY = /^(lobby|residential_lobby|entrance|women_entrance|foyer|porch|reception)$/;
const SERVICE = /(bath|toilet|wc|washroom|wudu|washbasin|basin|laundry|storage|store|closet|dressing|pantry|linen|luggage|shoe|maid|driver|staff|plant|electrical|mechanical|janitor|refuse|garbage)/;
const SOCIAL = /^(living|family_living|majlis|men_majlis|women_majlis|sitting|lounge|dining|family_dining)$/;
const rank = role => ENTRY.test(role) ? 0 : SOCIAL.test(role) ? 1 : SERVICE.test(role) ? 3 : 2;

// [{key:'F1', label:'الدور الأول', rooms:[{id, name, unit}]}], lowest storey first.
export function tourStops(building) {
  const levels = Array.isArray(building?.levels) ? building.levels : [];
  const out = [], seen = new Set();
  // a store's halls are its rooms: their order is the drawing's
  const hall = /warehouse|cold|industrial|factory|logistic/.test(String(building?.meta?.type || '').toLowerCase());
  for (const level of levels) {
    if (!level || !Number.isInteger(level.index) || isRoofLevel(level) || seen.has(level.index)) continue;
    const rooms = building.floors?.[level.template]?.rooms;
    if (!Array.isArray(rooms)) continue;
    const stops = [];
    for (const room of rooms) {
      if (!room || typeof room.id !== 'string' || !room.id || !Array.isArray(room.rect)) continue;
      const [, , w, d] = room.rect;
      if (!room.rect.every(Number.isFinite) || w < MIN_SIDE || d < MIN_SIDE) continue;
      if (stairRoom(room) || liftRoom(room) || PASSAGE.has(String(room.role || '').toLowerCase())) continue;
      stops.push({ id: room.id, name: spaceName(room.name, room.id, room.role), unit: typeof room.unit_id === 'string' ? room.unit_id : null,
        rank: hall ? 2 : rank(String(room.role || '').toLowerCase()), at: stops.length });
    }
    if (!stops.length) continue;
    // A storey of two dwellings names each room's dwelling; one dwelling needs no name.
    // The shared rooms come first, then one dwelling after the other as drawn; in each, the
    // order of a visit.
    // A hotel's rooms each with its bathroom are not dwellings to name: a unit of fewer
    // than three rooms is listed with the others.
    const units = [...new Set(stops.map(stop => stop.unit).filter(Boolean))];
    const named = units.length > 1 && units.every(unit => stops.filter(stop => stop.unit === unit).length >= 3);
    const group = stop => named && stop.unit ? 1 + units.indexOf(stop.unit) : 0;
    stops.sort((a, b) => group(a) - group(b) || a.rank - b.rank || a.at - b.at);
    for (const stop of stops) {
      stop.unit = group(stop) ? unitName(building, stop.unit) || 'الوحدة ' + group(stop) : null;
      delete stop.rank; delete stop.at;
    }
    seen.add(level.index);
    out.push({ key: 'F' + level.index, index: level.index, label: floorLabel(level.index), rooms: stops });
  }
  return out.sort((a, b) => a.index - b.index);
}

// The bar under the building, in the storey views («كشف الدور», «مسقط علوي») and inside a room.
export function installGuestTour(A, { message = () => {} } = {}) {
  const $ = id => document.getElementById(id);
  if (!A || $('guestTour')) return A?.guestTour || null;
  const bar = document.createElement('nav');
  bar.id = 'guestTour';
  bar.dir = 'rtl';
  bar.setAttribute('aria-label', 'جولة في الغرف');
  bar.hidden = true;
  bar.innerHTML = '<label class="guest-tour-floor"><span class="acs-sr">الدور</span><select id="guestTourFloor"></select></label>'
    + '<button type="button" id="guestTourNight" class="guest-tour-night" aria-pressed="false" hidden>ليلاً</button>'
    + '<div id="guestTourRooms" class="guest-tour-rooms" role="group" aria-label="غرف الدور"></div>'
    + '<button type="button" id="guestTourMore" class="guest-tour-more" aria-controls="guestTourRooms" hidden></button>';
  document.body.append(bar);
  const select = $('guestTourFloor'), list = $('guestTourRooms'), night = $('guestTourNight');
  const more = $('guestTourMore');
  // RTL rooms start on the right. One control pages along the row, then
  // offers to return to the beginning. It never changes the camera or room.
  function updateMore() {
    if (bar.hidden || !list.clientWidth) return;
    const overflow = list.scrollWidth - list.clientWidth;
    // Include the button in the width available without it. This also
    // avoids keeping it visible after a resize makes the whole row fit.
    const taken = more.hidden ? 0 : more.offsetWidth + (parseFloat(getComputedStyle(bar).columnGap) || 0);
    more.hidden = overflow <= taken + 1;
    if (more.hidden) return;
    const atEnd = Math.abs(list.scrollLeft) >= overflow - 2;
    more.textContent = atEnd ? '→' : '←';
    more.title = atEnd ? 'العودة إلى أول الغرف' : 'عرض المزيد من الغرف';
    more.setAttribute('aria-label', more.title);
  }
  more.addEventListener('click', () => {
    const end = list.scrollWidth - list.clientWidth;
    const offset = Math.abs(list.scrollLeft);
    list.scrollLeft = offset >= end - 2 ? 0 : -Math.min(end, offset + Math.max(60, list.clientWidth - 20));
    updateMore();
  });
  list.addEventListener('scroll', updateMore, { passive: true });
  if (typeof ResizeObserver === 'function') new ResizeObserver(updateMore).observe(list);
  else window.addEventListener('resize', updateMore);
  document.fonts?.ready.then(updateMore);
  night.addEventListener('click', () => {
    const on = A.setGuestNight?.(!A.guestNight?.());
    night.setAttribute('aria-pressed', String(!!on));
  });
  let stops = [], floor = null, shownFor = null, drawnFloor = null;
  const state = () => A.guestViewState?.() || null;
  const current = () => {
    const source = state()?.focusSource || '';
    const match = /^(F-?\d+)\|(.+)$/.exec(source);
    return match ? { floor: match[1], room: match[2] } : null;
  };
  function drawRooms() {
    const here = current(), storey = stops.find(s => s.key === floor) || stops[0];
    if (!storey) { list.replaceChildren(); more.hidden = true; return; }
    floor = storey.key;
    select.value = floor;
    const items = [];
    let unit = null;
    for (const room of storey.rooms) {
      // each dwelling's rooms follow its name
      if (room.unit && room.unit !== unit) {
        const heading = document.createElement('span');
        heading.className = 'guest-tour-unit';
        heading.textContent = room.unit;
        items.push(heading);
      }
      unit = room.unit;
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.room = room.id;
      button.textContent = room.name;
      if (room.unit) button.setAttribute('aria-label', room.name + ' – ' + room.unit);
      const on = state()?.mode === 'interior' && here?.floor === floor && here?.room === room.id;
      button.setAttribute('aria-pressed', String(on));
      button.addEventListener('click', () => visit(floor, room.id));
      items.push(button);
    }
    list.replaceChildren(...items);
    updateMore();
    // the current room in the middle of the line, wherever it was scrolled; another storey's
    // names from their first
    const pressed = list.querySelector('[aria-pressed="true"]');
    if (pressed) list.scrollLeft += pressed.getBoundingClientRect().left + pressed.offsetWidth / 2 - (list.getBoundingClientRect().left + list.clientWidth / 2);
    else if (floor !== drawnFloor) list.scrollLeft = 0;
    drawnFloor = floor;
    updateMore();
  }
  function visit(key, id) {
    if (A.guestView?.('interior', key, id) === false) message('تعذّر الوقوف داخل هذه الغرفة. جرّب غرفة أخرى أو «كشف الدور».');
    else message('');
  }
  select.addEventListener('change', () => {
    floor = select.value;
    // the storey views, from the side and from above, show the storey chosen. Inside a room the
    // view goes with it (launch test round 3, L3-19: the old room stayed on screen): into the
    // same room on that storey where there is one, else the storey seen from the side.
    const mode = state()?.mode, here = current();
    if (mode === 'cutaway' || mode === 'top') A.guestView?.(mode, floor);
    else if (mode === 'interior' && here?.floor !== floor) {
      const storey = stops.find(s => s.key === floor);
      if (!(here && storey?.rooms.some(room => room.id === here.room) && A.guestView?.('interior', floor, here.room) !== false))
        A.guestView?.('cutaway', floor);
    }
    drawRooms();
  });
  function sync() {
    const model = A.exportModel?.();
    if (model !== shownFor) {
      shownFor = model;
      try { stops = tourStops(model); } catch { stops = []; }
      select.replaceChildren(...stops.map(s => { const o = document.createElement('option'); o.value = s.key; o.textContent = s.label; return o; }));
      floor = null; drawnFloor = null;
    }
    const view = state();
    const open = Boolean(stops.length && ['cutaway', 'top', 'interior'].includes(view?.mode) && !A.walking?.());
    bar.hidden = !open;
    document.body.classList.toggle('acs-guest-touring', open);
    if (!open) return;
    floor = (view.mode === 'interior' ? current()?.floor : view.floorKey) || floor || stops[0].key;
    select.closest('label').hidden = stops.length < 2;
    night.hidden = typeof A.setGuestNight !== 'function';
    night.setAttribute('aria-pressed', String(!!A.guestNight?.()));
    drawRooms();
  }
  window.addEventListener('acs:guest-view', sync);
  window.addEventListener('acs:guest-walk', sync);
  window.addEventListener('acs:guest-night', sync);
  A.guestTour = { element: bar, sync, stops: () => stops };
  sync();
  return A.guestTour;
}
