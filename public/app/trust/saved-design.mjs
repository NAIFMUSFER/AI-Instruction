// The design saved on this device, and what may take its place (audit 2026-12-25).
//
// A project on this page has one saved design. Anything that puts another design on the
// screen (an example, a new description, an opened file, a version, a backup) used to be
// written over it, and only the examples asked first. The rule is attached to the act of
// replacing instead, here, whichever button led to it:
//   · an example as it was drawn is looked at; it never takes the place of his design;
//   · a design of the visitor's that gives way to another is first kept as a project of its
//     own («مشاريعي على هذا الجهاز»); what cannot be kept is not replaced;
//   · a newer design saved by another window is never written over.
import { ACS_TRUST } from './core.js';

const P = ACS_TRUST.persistence;
const DB_VERSION = 2, RECORDS = 'records', META = 'meta', VERSIONS = 'design_versions', POINTER = 'pointer';
/* Added to «another window saved a newer design» when this window holds changes of its own. */
export const CHANGES_HERE = 'ما غيّرته في هذه النافذة لم يُحفظ بعد.';

/* The database of one project, in the one format every reader shares. */
export function openStore(scope) {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open(scope, DB_VERSION);
    opening.onupgradeneeded = () => {
      const db = opening.result;
      for (const name of [RECORDS, VERSIONS]) if (!db.objectStoreNames.contains(name)) db.createObjectStore(name, {keyPath: 'record_id'});
      if (!db.objectStoreNames.contains(META)) db.createObjectStore(META);
    };
    opening.onsuccess = () => resolve(opening.result);
    opening.onerror = () => reject(opening.error || new Error('indexedDB open failed'));
    opening.onblocked = () => reject(Object.assign(new Error('indexedDB blocked'), {name: 'InvalidStateError'}));
  });
}

/* What a save holds that the visitor can change: the model, the notes, what was asked. */
export const contentOf = project => P.autosaveFingerprint(project);
/* Which design a saved project is. A save from before designs had a name is «earlier». */
export const designOf = project => project?.design_id || 'earlier';

const newest = rows => {
  const pick = P.chooseRecovery(rows), read = pick.chosen ? P.decode(pick.chosen) : null;
  return {id: read?.ok ? pick.chosen_id : null, project: read?.ok ? read.project : null, at: pick.chosen?.saved_at_ms || 0,
    records: pick.accepted.map(row => row.record_id)};
};
/* One transaction; `work` runs inside it, so nothing is written between its read and its write. */
function transact(db, stores, mode, work) {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(stores, mode);
    let result = null, refused = null;
    tx.oncomplete = () => resolve(result);
    tx.onerror = () => reject(refused || tx.error || new Error('transaction failed'));
    tx.onabort = () => reject(refused || tx.error || Object.assign(new Error('transaction aborted'), {name: 'AbortError'}));
    const refuse = error => { refused = error; try { tx.abort(); } catch { reject(error); } };
    try { work(tx, value => { result = value; }, refuse); } catch (error) { refuse(error); }
  });
}
const readAll = db => transact(db, [RECORDS], 'readonly', (tx, done) => {
  tx.objectStore(RECORDS).getAll().onsuccess = event => done(event.target.result || []);
});
const invalid = code => Object.assign(new Error('read-back validation failed: ' + code), {name: 'DataError'});

/* A new record beside the good one, read back and checked, then the pointer, then the old
   records. `check(stored)` runs in the transaction that writes, on what is saved at that moment. */
async function write(db, project, {origin, check = () => null}) {
  const plan = await transact(db, [RECORDS], 'readwrite', (tx, done, refuse) => {
    const store = tx.objectStore(RECORDS);
    store.getAll().onsuccess = event => {
      const stored = newest(event.target.result || []), refused = check(stored);
      if (refused) { refuse(refused); return; }
      const planned = P.planWrite({pointer: stored.id, records: stored.records}, project,
        {now: Math.max(Date.now(), stored.at + 1), origin, project_id: project.project_id || 'default'});
      if (!planned.ok) { refuse(Object.assign(new Error(planned.code), {code: planned.code})); return; }
      // An error thrown here ends the transaction as «aborted»; the page needs the reason (no room left).
      try { store.put(planned.plan.new_record); done(planned.plan); } catch (error) { refuse(error); }
    };
  });
  const back = P.validateRecord(await transact(db, [RECORDS], 'readonly', (tx, done) => {
    tx.objectStore(RECORDS).get(plan.new_record_id).onsuccess = event => done(event.target.result || null);
  }));
  if (!back.usable) throw invalid(back.code);
  await transact(db, [META], 'readwrite', tx => { tx.objectStore(META).put(plan.new_record_id, POINTER); });
  if (plan.prune.length) await transact(db, [RECORDS], 'readwrite', tx => plan.prune.forEach(id => tx.objectStore(RECORDS).delete(id)));
  return plan;
}

const kept = new Map();   // what this window kept: a save tried again keeps nothing twice
/* The design as a project of its own on this device; resolves to its link. */
export async function keepAsOwnProject(project) {
  const key = designOf(project) + ' ' + contentOf(project);
  if (kept.has(key)) return kept.get(key);
  const id = crypto.randomUUID(), scope = 'acs_guest_draft_' + id;
  const db = await openStore(scope);
  try { await write(db, {...project, own: true, generation_in_flight: false}, {origin: 'KEPT'}); }
  catch (error) {
    db.close();
    // Finish removing the partial copy before a caller lists projects or retries.
    // If another tab holds it open, deletion remains queued. Keep the original save error.
    try {
      await new Promise(resolve => {
        const removal = indexedDB.deleteDatabase(scope);
        removal.onsuccess = removal.onerror = removal.onblocked = resolve;
      });
    } catch { /* Storage itself may be unavailable. */ }
    throw error;
  }
  db.close();
  const link = {scope, href: '/?guest=1&project=' + id};
  kept.set(key, link);
  return link;
}

/* Saves what is on screen as this project's design.
   project  what is on screen (pProject): `own` false for an example as it was drawn;
   left     the visitor's designs that left the screen since the last save, oldest first;
   seen     {id, content} of the record this window last read or wrote;
   owns     whether a saved project is the visitor's own (an old save does not say).
   Resolves to {code, plan, kept, written}: SAVED, or EXAMPLE when an example is only looked
   at (plan is null when nothing had to be written). Throws DRAFT_CHANGED when another
   window saved a newer design, and whatever keeping or writing failed with: then the saved
   design is as it was. */
export async function saveDraft(db, project, {left = [], seen = {}, origin = 'AUTOSAVE', owns = saved => saved.own !== false} = {}) {
  const stored = newest(await readAll(db)), mine = Boolean(stored.project && owns(stored.project));
  const designs = [...left, project].filter(design => design.own !== false);
  const next = designs.at(-1) || (mine ? null : project);
  if (!next) return {code: 'EXAMPLE', plan: null, kept: 0, written: null};
  const content = contentOf(next);
  const changed = current => (current.project && owns(current.project) && current.id !== seen.id
    && ![seen.content, content].includes(contentOf(current.project))
    ? Object.assign(new Error('DRAFT_CHANGED'), {code: 'DRAFT_CHANGED', here: content !== seen.content}) : null);
  const refused = changed(stored);
  if (refused) throw refused;
  // Every other design of his, each once and in its latest state, before anything is written.
  const others = new Map();
  for (const design of [...(mine ? [stored.project] : []), ...designs]) others.set(designOf(design), design);
  others.delete(designOf(next));
  let count = 0;
  for (const design of others.values()) {
    if (contentOf(design) === content) continue;
    await keepAsOwnProject(design); count++;
  }
  const code = next === project ? 'SAVED' : 'EXAMPLE';
  if (code === 'EXAMPLE' && mine && contentOf(stored.project) === content) return {code, plan: null, kept: count, written: null};
  return {code, plan: await write(db, next, {origin, check: changed}), kept: count, written: next};
}
