// The software viewer and the WebGL studio share the same v2 database and
// verified payload format. Account storage is never opened by this adapter.
import { ACS_TRUST } from './core.js';
import { openStore } from './saved-design.mjs';

const records = ACS_TRUST.persistence;
function request(operation) {
  return new Promise((resolve, reject) => {
    operation.onsuccess = () => resolve(operation.result);
    operation.onerror = () => reject(operation.error);
  });
}

// A visitor's own project lives under «acs_guest_draft_<id>» (a new project) or, for the
// visitor at «/», under the default scope the WebGL studio saves to (engine-guard.js
// storageScope: the project, or the 20 × 25 example, «v2» or the pre-launch «v1»).
// Both are this visitor's design, in the same v2 database format (review 13).
const DEFAULT_SCOPE = /^acs_guest_(?:project|apartment_20x25)_v[12]$/;
export const isGuestScope = scope => typeof scope === 'string' &&
  (scope.startsWith('acs_guest_draft_') || DEFAULT_SCOPE.test(scope));

// Whether this browser holds a readable saved design under a scope. Never creates the
// database: one that does not exist is left not existing (review 13).
export async function guestDraftSaved(scope) {
  if (!isGuestScope(scope)) return false;
  try {
    if (typeof indexedDB.databases === 'function' &&
        !(await indexedDB.databases()).some(row => row.name === scope)) return false;
    const opening = indexedDB.open(scope);
    opening.onupgradeneeded = () => opening.transaction.abort();
    const db = await request(opening);
    try {
      if (!db.objectStoreNames.contains('records')) return false;
      const recovered = records.chooseRecovery(await request(db.transaction('records').objectStore('records').getAll()));
      const decoded = recovered.chosen && records.decode(recovered.chosen);
      return !!(decoded && decoded.ok && decoded.project?.model);
    } finally { db.close(); }
  } catch { return false; }
}

export async function openGuestDraft(scope) {
  if (!isGuestScope(scope)) throw new Error('INVALID_GUEST_SCOPE');
  let db = null;
  // Another window that deletes this project closes this connection: the next save opens it again.
  const connect = async () => { const opened = db = await openStore(scope); opened.onversionchange = () => { opened.close(); if (db === opened) db = null; }; };
  await connect();
  const recovered = records.chooseRecovery(await request(db.transaction('records').objectStore('records').getAll()));
  if (!recovered.chosen && recovered.code !== 'NO_RECORDS') {
    db.close();
    throw new Error('UNREADABLE_DRAFT');
  }
  const initial = recovered.chosen && records.decode(recovered.chosen);
  if (initial && !initial.ok) { db.close(); throw new Error('UNREADABLE_DRAFT'); }
  let project = initial?.project || {contract:'acs-local-project-payload/1', project_id:'default', current_revision:null, notes:[], generation_in_flight:false};
  let previous = recovered.chosen_id;
  async function save(model) {
    if (!db) await connect();
    const tx = db.transaction(['records','meta'],'readwrite');
    const done = new Promise((resolve,reject) => {
      tx.oncomplete = resolve;
      tx.onabort = () => reject(tx.error || new Error('DRAFT_WRITE_FAILED'));
      tx.onerror = () => reject(tx.error);
    });
    const store = tx.objectStore('records');
    try {
      const rows = await request(store.getAll());
      const current = records.chooseRecovery(rows);
      // Deleted in another window: what is on this screen is all there is of it, and saving replaces nothing.
      if (current.code === 'NO_RECORDS') previous = null;
      if (current.chosen_id !== previous) throw new Error('DRAFT_CHANGED');
      const nextProject = {...project, model, request_text:model.meta?.acs_apartment?.brief || project.request_text || ''};
      const plan = records.planWrite({pointer:previous, records:current.accepted.map(row=>row.record_id)}, nextProject,
        {now:Math.max(Date.now(),(current.chosen?.saved_at_ms || 0)+1),origin:'AUTOSAVE'});
      if (!plan.ok) throw new Error(plan.code);
      const record = plan.plan.new_record;
      await request(store.add(record));
      if (!records.validateRecord(await request(store.get(record.record_id))).usable) throw new Error('DRAFT_VALIDATION_FAILED');
      tx.objectStore('meta').put(record.record_id,'pointer');
      for (const id of plan.plan.prune) store.delete(id);
      await done;
      previous=record.record_id;
      project=nextProject;
    } catch(error) {
      try { tx.abort(); } catch {}
      await done.catch(()=>{});
      throw error;
    }
  }
  return {model:project.model || null, save};
}
