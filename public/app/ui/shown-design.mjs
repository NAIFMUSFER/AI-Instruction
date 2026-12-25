// The design on screen, beyond its geometry: which design it is, what was asked for it and the
// notes written on it. They are saved together, put back together and leave together (audit
// 2026-12-25). Each had its own owner before: a restored project came back without its notes,
// and a note written on one building stayed attached to the next one.
import { swatchClass } from './finish-palette.mjs';

const $ = id => document.getElementById(id);
const same = (a, b) => a === b || (Boolean(a && b) && JSON.stringify(a) === JSON.stringify(b));

/* A note as it may be put back: a saved project can be a file a person edited. */
function readNote(note) {
  if (!note || typeof note !== 'object' || typeof note.text !== 'string' || !note.text.trim()) return null;
  const word = value => (typeof value === 'string' ? value : '');
  const at = Array.isArray(note.p) && note.p.length === 3 && note.p.every(Number.isFinite) ? note.p.slice() : null;
  return {kind: word(note.kind) || 'تعديل', text: note.text, layer: word(note.layer), floor: word(note.floor), room: word(note.room),
    tag: word(note.tag), ...(at ? {p: at} : {}), ...(note.done ? {done: true} : {})};
}

export function createShownDesign({THREE, scene, camera, status, esc, layerNames, colours, floorLabel, roomTitle, applyFinish, exportName, apply}) {
  let id = null, request = '', noteMode = false, noteTarget = null, notePoint = null;
  const notes = [], markers = new THREE.Group(), modal = $('noteModal');
  scene.add(markers);

  function addMarker(p, idx) {
    const dot = new THREE.Mesh(new THREE.SphereGeometry(0.22, 14, 12), new THREE.MeshBasicMaterial({color: 0xffb020}));
    dot.position.copy(p); dot.name = 'NOTE|' + idx; markers.add(dot);
    const ring = new THREE.Mesh(new THREE.RingGeometry(0.3, 0.42, 20),
      new THREE.MeshBasicMaterial({color: 0xffb020, side: THREE.DoubleSide, transparent: true, opacity: 0.7}));
    ring.position.copy(p); ring.lookAt(camera.position); markers.add(ring);
  }
  function render() {
    for (const mark of [...markers.children]) { markers.remove(mark); mark.geometry.dispose(); mark.material.dispose(); }
    const box = $('notesList'); box.innerHTML = '';
    $('noteCount').textContent = notes.length;
    notes.forEach((n, i) => {
      if (n.p) addMarker(new THREE.Vector3(...n.p), i);
      const row = document.createElement('div'); row.className = 'noteItem' + (n.done ? ' done' : '');
      row.innerHTML = '<span class="del" data-i="' + i + '">✕</span><b>' + esc(n.kind) + '</b> — ' + esc(n.room) + ' (' + esc(n.layer)
        + ')<br><span class="acs-dim-80">' + esc(n.text) + '</span>' + (n.done ? '<br><span class="ok">✓ نُفّذت</span>' : '');
      row.querySelector('.del').onclick = () => { notes.splice(i, 1); render(); };
      box.appendChild(row);
    });
  }
  const setNotes = list => { notes.splice(0, notes.length, ...(Array.isArray(list) ? list : []).map(readNote).filter(Boolean)); render(); };

  /* Called for every model that takes the screen, before the one there leaves it. The same
     design changed keeps its identity and its notes; any other is another design: it starts
     without the notes of the last, which leave with it (window.ACS.designLeaves, the local
     save's record of what is replaced). `design`, `request`: known when a saved one is put back. */
  function show(next, previous, {edit = false, design, request: asked = ''} = {}) {
    if (edit || (design === undefined && same(next, previous))) return;
    if (previous) window.ACS?.designLeaves?.();
    id = design === undefined ? crypto.randomUUID() : design; request = asked;
    // A member's notes go to «تعديل بالكتابة» in his project from here: they outlive the view.
    if (notes.length && !window.ACS?.memberStudio) setNotes([]);
  }

  function openNote(obj, point) {
    noteTarget = obj; notePoint = point.clone();
    const t = (obj.userData.tag || '').split('|');
    $('nmTarget').textContent = (layerNames[t[0]] || t[0]) + ' · الدور: ' + floorLabel(t[1]) + ' · الغرفة: ' + roomTitle(obj.userData.tag);
    $('nmText').value = ''; $('nmColorMsg').textContent = '';
    modal.classList.add('on');
    setTimeout(() => $('nmText').focus(), 50);
  }
  colours.forEach(([name, hex], ix) => {
    const swatch = document.createElement('i'); swatch.className = swatchClass(ix); swatch.title = name; swatch.dataset.hex = hex;
    swatch.onclick = () => { $('nmColor').value = hex; [...swatch.parentElement.children].forEach(c => c.classList.toggle('on', c === swatch)); };
    $('nmSwatches').appendChild(swatch);
  });
  document.querySelectorAll('.nm-color .cbtn').forEach(button => {
    button.onclick = () => {
      if (!noteTarget) { $('nmColorMsg').textContent = 'حدّد عنصراً أولاً.'; return; }
      const said = applyFinish(noteTarget.userData.tag || '', button.dataset.surface, $('nmColor').value, noteTarget);
      $('nmColorMsg').textContent = said; status.textContent = said;
    };
  });
  // A written note stays a note until it is carried out. A colour word in it used to paint the
  // element and mark the whole note done («أزل الجدار الأبيض»); the colours are in the dialog.
  $('nmSave').onclick = () => {
    const text = $('nmText').value.trim();
    if (!text) { $('nmText').focus(); return; }
    const tag = noteTarget.userData.tag || '', t = tag.split('|');
    notes.push({kind: $('nmKind').value, text, layer: layerNames[t[0]] || t[0], floor: floorLabel(t[1]), room: roomTitle(tag),
      tag, p: [notePoint.x, notePoint.y, notePoint.z]});
    modal.classList.remove('on'); render();
    status.textContent = 'أُضيفت ملاحظة (' + notes.filter(n => !n.done).length + ' بانتظار التنفيذ). '
      + (window.ACS?.memberStudio ? 'انقلها إلى «تعديل بالكتابة» في مشروعك لتنفيذها.'
        : window.ACS?.guest ? 'تنفيذها بالذكاء الاصطناعي يكون من حسابك بعد تسجيل الدخول؛ ويمكنك تصديرها الآن.'
          : 'اضغط «تنفيذ التعديلات».');
  };
  $('nmCancel').onclick = () => modal.classList.remove('on');
  $('bNoteMode').onclick = function () {
    noteMode = !noteMode; this.classList.toggle('active', noteMode);
    status.textContent = noteMode ? 'وضع التعليق مفعّل — انقر أي عنصر لكتابة طلب تعديل.' : 'أُوقف وضع التعليق.';
  };
  $('bNotesExport').onclick = () => {
    if (!notes.length) { status.textContent = 'لا توجد ملاحظات.'; return; }
    const lines = notes.map((n, i) => (i + 1) + '. [' + n.kind + '] ' + n.layer + ' · ' + n.floor + ' · ' + n.room + ' → ' + n.text);
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([lines.join('\n') + '\n\n---\nJSON:\n' + JSON.stringify(notes, null, 1)], {type: 'text/plain;charset=utf-8'}));
    link.download = exportName('notes'); link.click();
  };
  $('bNotesApply').onclick = async () => {
    const pending = notes.filter(n => !n.done);
    if (!pending.length) { status.textContent = notes.length ? '✓ كل الملاحظات نُفّذت.' : 'أضِف ملاحظة واحدة على الأقل.'; return; }
    if (await apply(pending)) setNotes([]);
  };

  return {show, notes, setNotes, openNote, noteMode: () => noteMode,
    /* What is saved with the model (trust/wiring.js pProject). */
    saved: () => ({design_id: id, request_text: request, notes: notes.map(note => ({...note}))})};
}

