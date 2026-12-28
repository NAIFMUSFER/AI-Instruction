/* «مشاريعي على هذا الجهاز»: every local guest project in this browser, with a
   link back to it, and the only way to move one to another device (download
   the JSON, then import it there). Listing never creates, upgrades or writes a project. */
const SCOPE = /^acs_guest_(project_v[12]|apartment_20x25_v[12]|draft_([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}))$/;
const EARLIER = /_v1$/;
const when = new Intl.DateTimeFormat('ar-SA-u-nu-latn-ca-gregory', {dateStyle: 'medium', timeStyle: 'short'});

export function guestProjectHref(scope) {
  const m = SCOPE.exec(scope);
  if (!m) return null;
  // «v1» is what this browser saved before the launch: kept as it was, opened from here only.
  const earlier = EARLIER.test(scope) ? '&saved=v1' : '';
  if (m[1].startsWith('project_v')) return '/?guest=1' + earlier;
  if (m[1].startsWith('apartment_20x25_v')) return '/?guest=1&example=apartment-20x25' + earlier;
  return '/?guest=1&project=' + m[2];
}
function request(operation) {
  return new Promise((resolve, reject) => {
    operation.onsuccess = () => resolve(operation.result);
    operation.onerror = () => reject(operation.error);
  });
}
// `own`: the visitor changed the example or wrote on it, so it is a project of his.
function describeProject({model, own = false}) {
  const apartment = model?.meta?.acs_apartment?.source === 'synthetic_sample';
  const villa = model?.meta?.acs_sample?.source === 'synthetic_sample' && model.meta.acs_sample.kind === 'villa';
  const example = villa ? 'الفيلا التجريبية' : apartment ? 'العمارة التجريبية' : '';
  return {sample: Boolean(example) && !own, name: example ? example + (own ? ' بتعديلاتك' : '') : String(model?.meta?.name || 'مشروع محلي'), facts: facts(model)};
}
// Arabic number agreement: دور واحد، دوران، ٣ أدوار، ١١ دورًا.
const count = (n, one, two, few, many) => n === 1 ? one : n === 2 ? two : n <= 10 ? `${n} ${few}` : `${n} ${many}`;
const floors = n => count(n, 'دور واحد', 'دوران', 'أدوار', 'دورًا');
const flats = n => count(n, 'شقة واحدة', 'شقتان', 'شقق', 'شقة');
function facts(model) {
  const a = model?.meta?.acs_apartment;
  if (a) return `${a.width_m} × ${a.depth_m} م · ${floors(a.occupied_levels)} · ${flats(a.units_total)}`;
  const levels = (model?.levels || []).filter(level => level.kind !== 'roof').length;
  const w = model?.site?.w, d = model?.site?.d;
  return [Number.isFinite(w) && Number.isFinite(d) ? `${w} × ${d} م` : null, levels ? floors(levels) : null].filter(Boolean).join(' · ');
}
// Isolate just the measurements so an RTL list still shows width before depth.
export function projectDetail(text) {
  const detail = document.createElement('span');
  const size = /\d+(?:\.\d+)? × \d+(?:\.\d+)?/.exec(text);
  if (!size) { detail.textContent = text; return detail; }
  const pair = document.createElement('bdi');
  pair.dir = 'ltr';
  pair.textContent = size[0];
  detail.append(text.slice(0, size.index), pair, text.slice(size.index + size[0].length));
  return detail;
}
async function readProject(scope, persistence) {
  let db, missing = false;
  try {
    // A database can disappear after databases(), or the current project may never
    // have been saved. Even opening without a version would create an empty database.
    const opening = indexedDB.open(scope);
    opening.onupgradeneeded = event => {
      missing = event.oldVersion === 0;
      opening.transaction.abort();
    };
    db = await request(opening);
    if (!db.objectStoreNames.contains('records')) return {scope, empty: true};
    const records = await request(db.transaction('records').objectStore('records').getAll());
    const pick = persistence.chooseRecovery(records);
    if (!pick.chosen) return {scope, empty: pick.code === 'NO_RECORDS', unreadable: pick.code !== 'NO_RECORDS'};
    const decoded = persistence.decode(pick.chosen);
    const project = decoded?.ok ? decoded.project : null;
    if (!project?.model) return {scope, unreadable: true};
    return {scope, savedAt: pick.chosen.saved_at_ms, ...describeProject(project)};
  } catch { return missing ? {scope, empty: true, missing: true} : {scope, unreadable: true}; }
  finally { try { db?.close(); } catch {} }
}

export async function listGuestProjects(A, currentScope) {
  let names = null;
  try { names = typeof indexedDB.databases === 'function' ? (await indexedDB.databases()).map(row => row.name) : null; } catch {}
  const scopes = new Set((names || []).filter(name => SCOPE.test(name || '')));
  if (SCOPE.test(currentScope || '')) scopes.add(currentScope);
  const rows = await Promise.all([...scopes].map(scope => readProject(scope, A.persistence)));
  for (const row of rows) {
    row.current = row.scope === currentScope; row.href = guestProjectHref(row.scope);
    row.earlier = EARLIER.test(row.scope);
    // The open project may not be saved yet: describe what is on screen, honestly marked.
    const live = row.current && !row.savedAt && !row.unreadable ? A.exportModel?.() : null;
    if (live) Object.assign(row, describeProject({model: live, own: A.guestWorkspace?.savedSubject?.() === 'draft'}), {empty: false, unsaved: true});
    // An example opened over the saved design is on screen, not that design: it opens again.
    row.behind = row.current && Boolean(row.savedAt) && !row.sample && A.guestWorkspace?.savedSubject?.() === 'example';
  }
  rows.sort((a, b) => Number(b.current) - Number(a.current) || (b.savedAt || 0) - (a.savedAt || 0));
  // A missing database can only describe a project still on screen.
  return {complete: names !== null, rows: rows.filter(row => row.current || !(row.missing || (row.earlier && row.empty)))};
}

/* Every design that gave way to another is kept here, so the list has its way out: asked
   twice, in place, and gone from this device for good. */
function deleteButton(scope, name, item) {
  const button = document.createElement('button');
  button.type = 'button'; button.textContent = 'حذف'; button.className = 'guest-project-delete';
  button.setAttribute('aria-label', 'حذف ' + name);
  button.addEventListener('blur', () => { if (button.disabled) return; button.textContent = 'حذف'; button.setAttribute('aria-label', 'حذف ' + name); delete button.dataset.sure; });
  button.addEventListener('click', async () => {
    if (!button.dataset.sure) { button.dataset.sure = '1'; button.textContent = 'احذفه نهائيًا؟'; button.setAttribute('aria-label', 'تأكيد حذف ' + name + ' نهائيًا'); return; }
    button.disabled = true;
    try {
      await new Promise((resolve, reject) => {
        const gone = indexedDB.deleteDatabase(scope);
        gone.onsuccess = resolve; gone.onerror = () => reject(gone.error);
        // Another window is reading or saving it: the browser keeps the request, and carries it out when that window lets go.
        gone.onblocked = () => { button.textContent = 'مفتوح في نافذة أخرى: يُحذف عند إغلاقها'; };
      });
      (item.nextElementSibling || item.previousElementSibling)?.querySelector('a,button')?.focus();
      item.remove();
    } catch { button.disabled = false; button.textContent = 'تعذّر الحذف. أعد المحاولة'; }
  });
  return button;
}

export async function openGuestProjectsDialog(A, currentScope) {
  document.getElementById('guestProjectsDialog')?.remove();
  const previous = document.activeElement;
  const dialog = document.createElement('dialog');
  dialog.id = 'guestProjectsDialog'; dialog.dir = 'rtl';
  dialog.setAttribute('aria-labelledby', 'guestProjectsTitle');
  dialog.innerHTML = `
    <h2 id="guestProjectsTitle">مشاريعي على هذا الجهاز</h2>
    <p>هذه المشاريع محفوظة في هذا المتصفح على هذا الجهاز فقط، ولا تظهر وحدها على جهاز آخر.</p>
    <ul id="guestProjectsList" aria-busy="true"><li>جارٍ قراءة المشاريع…</li></ul>
    <section aria-labelledby="guestMoveTitle">
      <h3 id="guestMoveTitle">نقل مشروع إلى جهاز آخر</h3>
      <ol>
        <li>افتح المشروع هنا، ثم اضغط «تنزيل هذا المشروع». يُحفظ ملف JSON على جهازك.</li>
        <li>أرسل الملف لنفسك، بالبريد أو واتساب مثلًا.</li>
        <li>على الجهاز الآخر افتح الموقع، ثم «•••» ← «مشاريعي على هذا الجهاز» ← «استيراد مشروع من ملف» واختر الملف.</li>
      </ol>
      <div class="guest-projects-actions">
        <button id="guestProjectsDownload" type="button">تنزيل هذا المشروع (JSON)</button>
        <button id="guestProjectsImport" type="button">استيراد مشروع من ملف</button>
      </div>
      <p id="guestProjectsImportNote">يُفتح الملف مكان المشروع المفتوح الآن، ويبقى ذلك المشروع محفوظًا وحده في هذه القائمة.</p>
    </section>
    <button id="guestProjectsClose" type="button">إغلاق</button>`;
  document.body.append(dialog);
  const $ = id => dialog.querySelector('#' + id);
  $('guestProjectsClose').addEventListener('click', () => dialog.close());
  $('guestProjectsDownload').addEventListener('click', () => document.getElementById('bJson')?.click());
  $('guestProjectsImport').addEventListener('click', () => { dialog.close(); document.getElementById('impFile')?.click(); });
  dialog.addEventListener('close', () => { dialog.remove(); if (previous?.isConnected) previous.focus(); }, {once: true});
  dialog.showModal();
  $('guestProjectsClose').focus();
  const {complete, rows} = await listGuestProjects(A, currentScope);
  if (!dialog.isConnected) return dialog;
  const list = $('guestProjectsList');
  list.replaceChildren(...rows.map(row => {
    const item = document.createElement('li');
    const title = document.createElement('strong');
    title.textContent = row.unreadable ? 'مشروع تعذّرت قراءته' : row.empty ? 'مسودة فارغة' : row.name;
    item.append(title);
    const detail = projectDetail([row.earlier ? 'من نسخة سابقة للموقع' : null, row.facts, row.savedAt ? 'آخر حفظ: ' + when.format(row.savedAt) : row.unsaved ? 'لم يُحفظ بعد' : null].filter(Boolean).join(' · '));
    if (detail.textContent) item.append(detail);
    if (row.current && !row.behind) {
      const mark = document.createElement('em'); mark.textContent = 'المشروع المفتوح الآن'; item.append(mark);
      item.setAttribute('aria-current', 'true');
    } else if (row.href) {
      const link = document.createElement('a'); link.href = row.href; link.textContent = 'فتح';
      link.setAttribute('aria-label', 'فتح ' + title.textContent);
      item.append(link);
      if (!row.current) item.append(deleteButton(row.scope, title.textContent, item));
    }
    return item;
  }));
  if (!complete) {
    const note = document.createElement('li');
    note.textContent = 'هذا المتصفح لا يسمح بعرض كل المشاريع؛ يظهر المشروع المفتوح فقط.';
    list.append(note);
  }
  list.setAttribute('aria-busy', 'false');
  return dialog;
}
