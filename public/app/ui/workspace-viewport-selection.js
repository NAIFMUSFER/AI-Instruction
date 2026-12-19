/* ============================================================================
   Canonical viewport selection bridge.

   This file owns NO geometry and NO engineering edit path. It translates an
   already-rendered mesh hit into an identity that the existing Phase 6
   workspace can inspect. Presentation highlighting lives outside BUILDING and
   never enters model hashes, revisions, BIM or exports.
   ========================================================================== */

import {
  canonicalWarehouseIdentityForMesh,
  parseWarehouseMeshAddress,
} from '../render/warehouse-canonical-identity.js';
import { covers } from '../core/room-shape.mjs';
import { createTapTracker } from './tap-gesture.mjs';

const OWNER_TYPES = new Set([
  'WALL','FLOOR','ROOF','CEILING','SLAB','RACK','LANE','STATION','CONVEYOR','DOCK'
]);
const OPENING_TYPES = new Set(['DOOR','WINDOW']);

function asId(v) {
  return (typeof v === 'string' && v.length > 0 && v.length <= 240) ? v : null;
}

function levelForToken(building, token) {
  const levels = Array.isArray(building && building.levels) ? building.levels : [];
  const m = /^F(-?\d+)$/.exec(String(token || ''));
  if (m) {
    const idx = Number(m[1]);
    return levels.find(l => Number(l && l.index) === idx) || null;
  }
  return levels.find(l => l && String(l.template) === String(token)) || null;
}

function roomAt(building, template, roomId) {
  const floor = building && building.floors && building.floors[template];
  const rooms = floor && Array.isArray(floor.rooms) ? floor.rooms : [];
  return rooms.find(r => r && asId(r.id) && r.id === roomId) || null;
}

function effectivelyPresentationOnly(mesh) {
  const u = (mesh && mesh.userData) || {};
  return !!(u.presentation_context || u.acs_visual_only || u.visual_only || u.presentation_only);
}

function parseMeshTag(mesh) {
  const name = asId(mesh && mesh.name);
  if (!name || name.indexOf('|') < 0) return null;
  const p = name.split('|');
  if (p.length < 3) return null;
  return {name, hit_kind:String(p[0] || '').toUpperCase(), level_token:p[1], room_id:p[2], tail:p.slice(3)};
}

function ownerSpaceSelection(tag, level, room, buildingId) {
  if (!tag || !level || !room || !asId(level.template) || !asId(room.id)) return null;
  const levelIndex = Number(level.index);
  if (!Number.isSafeInteger(levelIndex)) return null;
  const bid = asId(buildingId) || 'bld_0';
  return {
    target_id: `${bid}.${level.template}.${room.id}`,
    target_kind: 'SPACE',
    hit_kind: tag.hit_kind,
    identity_strength: 'OWNER_SPACE',
    level_index: levelIndex,
    template: level.template,
    room_id: room.id,
    mesh_name: tag.name,
    writes_to_model: false
  };
}

function exactWarehouseSelection(mesh, tag, building, buildingId) {
  const address = parseWarehouseMeshAddress(tag && tag.name);
  if (!address) return {handled:false, selection:null};

  const exact = canonicalWarehouseIdentityForMesh(mesh, building, buildingId);
  if (exact) {
    const selection = {
      target_id: exact.target_id,
      target_kind: exact.target_kind,
      hit_kind: tag.hit_kind,
      identity_strength: exact.identity_strength,
      level_index: exact.renderer_locator.level_index,
      template: exact.template,
      room_id: exact.room_id,
      space_id: exact.space_id,
      collection: exact.collection,
      canonical_selector: exact.canonical_selector,
      source_id: exact.source_id,
      mesh_name: tag.name,
      writes_to_model: false
    };
    if (Object.prototype.hasOwnProperty.call(exact, 'provenance'))
      selection.provenance = exact.provenance;
    return {handled:true, selection};
  }

  // Known warehouse renderer address, but exact nested identity is not provable.
  // Preserve the pre-existing safe boundary: select only the proven owning space.
  // Never promote the renderer array position into rack/dock/lane/station identity.
  const level = levelForToken(building, tag.level_token);
  const room = level && asId(level.template) ? roomAt(building, level.template, tag.room_id) : null;
  return {handled:true, selection:ownerSpaceSelection(tag, level, room, buildingId)};
}

export function canonicalSelectionForMesh(mesh, building, buildingId='bld_0') {
  if (!mesh || !building || effectivelyPresentationOnly(mesh)) return null;
  const tag = parseMeshTag(mesh);
  if (!tag) return null;

  // Warehouse renderers fan one canonical rack/dock/lane/station record into
  // several meshes and often use presentation layer prefixes such as FURN,
  // SAFETY or ELEC. Resolve those known addresses before the generic hit-kind
  // whitelist. Exact selection is allowed only when the canonical record has a
  // unique explicit stable id; otherwise this path falls back to owner SPACE.
  const warehouse = exactWarehouseSelection(mesh, tag, building, buildingId);
  if (warehouse.handled) return warehouse.selection;

  if (!OWNER_TYPES.has(tag.hit_kind) && !OPENING_TYPES.has(tag.hit_kind)) return null;

  const level = levelForToken(building, tag.level_token);
  if (!level || !asId(level.template)) return null;
  const levelIndex = Number(level.index);
  if (!Number.isSafeInteger(levelIndex)) return null;
  const template = level.template;
  const room = roomAt(building, template, tag.room_id);
  if (!room || !asId(room.id)) return null;
  const bid = asId(buildingId) || 'bld_0';

  if (OPENING_TYPES.has(tag.hit_kind)) {
    if (!tag.tail.length || !/^\d+$/.test(String(tag.tail[0]))) return null;
    const index = Number(tag.tail[0]);
    const key = tag.hit_kind === 'DOOR' ? 'doors' : 'windows';
    const list = Array.isArray(room[key]) ? room[key] : [];
    if (!Number.isSafeInteger(index) || index < 0 || index >= list.length) return null;
    const opening = list[index] || {};
    const fallback = `${bid}.${template}.${room.id}.${tag.hit_kind.toLowerCase()}_${index}`;
    return {
      target_id: asId(opening.id) || fallback,
      target_kind: tag.hit_kind,
      hit_kind: tag.hit_kind,
      identity_strength: 'EXACT',
      level_index: levelIndex,
      template,
      room_id: room.id,
      mesh_name: tag.name,
      writes_to_model: false
    };
  }

  // The current renderer often splits a canonical room boundary into several
  // WALL/FLOOR/ROOF/etc. meshes. Those segments are not independent canonical
  // authoring identities. Selecting one therefore selects only the proven owner
  // SPACE and says so explicitly instead of fabricating a wall/rack/dock id.
  return ownerSpaceSelection(tag, level, room, buildingId);
}

export function meshesForCanonicalSelection(meshes, targetId, building, buildingId='bld_0') {
  if (!Array.isArray(meshes) || !asId(targetId)) return [];
  const out = [];
  for (const mesh of meshes) {
    const sel = canonicalSelectionForMesh(mesh, building, buildingId);
    if (sel && sel.target_id === targetId) out.push(mesh);
  }
  return out;
}

function collectMeshes(root) {
  const out = [];
  if (!root) return out;
  if (typeof root.traverse === 'function') {
    root.traverse(o => { if (o && o.isMesh) out.push(o); });
    return out;
  }
  const walk = o => {
    if (!o) return;
    if (o.isMesh) out.push(o);
    if (Array.isArray(o.children)) o.children.forEach(walk);
  };
  walk(root);
  return out;
}

// An unfinished floor uses one shared slab per storey. Its mesh has no
// room id. Resolve the top face in plan coordinates and stop at this slab
// even if the point is ambiguous, so a downstairs window cannot win the tap.
function slabOwner(tag, point, building, bid) {
  const level = levelForToken(building, tag.level_token);
  const rooms = building?.floors?.[level?.template]?.rooms;
  if (!level || !Array.isArray(rooms) || !Number.isFinite(point.x) || !Number.isFinite(point.z)) return null;
  const owners = rooms.filter(r => r && asId(r.id) && covers(r, point.x, point.z));
  return owners.length === 1 ? ownerSpaceSelection(tag, level, owners[0], bid) : null;
}

function visibleInHierarchy(obj) {
  let p = obj;
  while (p) { if (p.visible === false) return false; p = p.parent; }
  return true;
}

export function installWorkspaceViewportSelection(deps={}) {
  if (typeof window === 'undefined' || typeof document === 'undefined')
    return {installed:false, reason:'NO_BROWSER'};
  const {THREE, renderer, scene, late, openWorkspace} = deps;
  const canvas = renderer && renderer.domElement;
  if (!THREE || !THREE.Raycaster || !THREE.Vector2 || !canvas || !scene || !late)
    return {installed:false, reason:'MISSING_RENDER_DEPS'};
  if (window.__ACS_VIEWPORT_SELECTION && window.__ACS_VIEWPORT_SELECTION.installed)
    return window.__ACS_VIEWPORT_SELECTION;

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let helpers = [];
  let destroyed = false;
  const previousSelectHook = window.__ACS_ON_SELECT;

  function clearHighlight() {
    window.ACS?.requestGuestRender?.();
    for (const h of helpers) {
      try { scene.remove(h); } catch (e) {}
      try { if (h.geometry && h.geometry.dispose) h.geometry.dispose(); } catch (e) {}
      try { if (h.material && h.material.dispose) h.material.dispose(); } catch (e) {}
    }
    helpers = [];
  }

  function buildingId() {
    const acs = window.ACS;
    try {
      const p = acs && acs.workspace && acs.workspace.project ? acs.workspace.project() : null;
      if (p && asId(p.building_id)) return p.building_id;
    } catch (e) {}
    return 'bld_0';
  }

  function highlightTarget(targetId) {
    clearHighlight();
    const building = late.lastBuilding;
    const root = late.model;
    if (!building || !root || !asId(targetId)) return 0;
    const matches = meshesForCanonicalSelection(collectMeshes(root).filter(visibleInHierarchy),
      targetId, building, buildingId()).slice(0, 96);
    for (const mesh of matches) {
      try {
        const h = new THREE.BoxHelper(mesh, 0x22d3ee);
        h.name = 'ACS_SELECTION_HIGHLIGHT';
        h.userData = h.userData || {};
        h.userData.presentation_context = true;
        h.userData.acs_selection_highlight = true;
        scene.add(h); helpers.push(h);
      } catch (e) {}
    }
    return helpers.length;
  }

  // A guest gets a plain room card over the still-visible building; the
  // engineering inspector stays one explicit button away («تفاصيل هندسية»).
  async function selectInWorkspace(selection, mesh, resolve) {
    if (!selection) return false;
    const card = window.ACS && window.ACS.guest ? window.ACS.guestRoomCard : null;
    if (card && typeof card.show === 'function') {
      highlightTarget(selection.target_id);
      // A colour change may detach a repeated storey from its shared template.
      // Resolve the actual physical room again before opening its project.
      const inspectHit = () => {
        const current = resolve(late.lastBuilding, buildingId());
        if (!current || current.level_index !== selection.level_index || current.room_id !== selection.room_id) return false;
        return openInspector(current);
      };
      if (card.show(selection, {mesh, clearHighlight, openInspector: inspectHit})) return true;
    }
    return openInspector(selection);
  }

  async function openInspector(selection) {
    let acs = window.ACS;
    // Reuse the existing panel entry on every viewport selection when available.
    // If the workspace was already loaded, openWorkspace() re-attaches the current
    // exported canonical project before selection; this prevents a new model from
    // being inspected through a stale previous workspace project.
    if (typeof openWorkspace === 'function') {
      try { if (await Promise.resolve(openWorkspace()) === false) return false; } catch (e) { return false; }
      acs = window.ACS;
    } else if (acs && acs.workspace) {
      try { if (typeof acs.workspace.open === 'function') acs.workspace.open(); } catch (e) {}
    }
    if (!(acs && acs.workspace && typeof acs.workspace.select === 'function')) return false;
    acs.workspace.select(selection.target_id, selection.level_index);
    const live = document.getElementById('acsLiveRegion');
    if (live) {
      const qualifier = selection.identity_strength === 'OWNER_SPACE'
        ? `؛ ${selection.hit_kind} جزء مشتق، فتم تحديد الفراغ المالك` : '';
      live.textContent = `تم تحديد ${selection.target_kind}: ${selection.target_id}${qualifier}`;
    }
    return true;
  }

  async function hitAt(clientX, clientY) {
    const root = late.model, camera = late.camera, building = late.lastBuilding;
    if (!root || !camera || !building) return null;
    // Measuring, commenting and walking own the tap while they are active.
    if (window.ACS && typeof window.ACS.viewportBusy === 'function' && window.ACS.viewportBusy()) return null;
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
    pointer.y = -(((clientY - rect.top) / rect.height) * 2 - 1);
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObject(root, true) || [];
    for (const hit of hits) {
      if (!hit || !hit.object || !visibleInHierarchy(hit.object)) continue;
      const tag = parseMeshTag(hit.object);
      if (tag?.hit_kind === 'FLOOR' && tag.room_id === 'slab' && /^(?:shape_)?\d+$/.test(tag.tail[0])
          && !effectivelyPresentationOnly(hit.object)) {
        if (!(hit.face?.normal?.y > 0.99) || !hit.point?.clone || !hit.object.parent?.worldToLocal) return null;
        const point = hit.object.parent.worldToLocal(hit.point.clone());
        const resolve = (model, bid) => slabOwner(tag, point, model, bid);
        const selection = resolve(building, buildingId());
        // A shared slab must never receive a single room's colour change.
        if (selection) await selectInWorkspace(selection, null, resolve);
        return selection;
      }
      const resolve = (model, bid) => canonicalSelectionForMesh(hit.object, model, bid);
      const selection = resolve(building, buildingId());
      if (!selection) continue;
      await selectInWorkspace(selection, hit.object, resolve);
      return selection;
    }
    return null;
  }

  // Orbit, pan and pinch share pointerdown with a tap: only a real tap selects.
  const taps = createTapTracker(canvas, {onTap: e => { void hitAt(Number(e.clientX), Number(e.clientY)); }});

  window.__ACS_ON_SELECT = function(id) {
    if (typeof previousSelectHook === 'function') {
      try { previousSelectHook(id); } catch (e) {}
    }
    highlightTarget(id);
  };


  const api = {
    installed:true,
    hitAt,
    highlightTarget,
    clearHighlight,
    destroy(){
      if (destroyed) return;
      destroyed = true;
      taps.destroy();
      clearHighlight();
      if (window.__ACS_ON_SELECT === api.selectHook) window.__ACS_ON_SELECT = previousSelectHook;
      if (window.__ACS_VIEWPORT_SELECTION === api) delete window.__ACS_VIEWPORT_SELECTION;
    }
  };
  api.selectHook = window.__ACS_ON_SELECT;
  window.__ACS_VIEWPORT_SELECTION = api;
  return api;
}
