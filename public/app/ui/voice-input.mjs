// Speaking instead of typing (launch goal «الكلام», 2026-12-09): a microphone button beside a
// text box. The browser's own speech recognition turns the words into text, in Saudi Arabic
// by default; the text lands in the box as if typed, and nothing is sent until the owner
// presses the form's own button. ACS never receives the sound: only the text the browser
// writes (Chrome sends the sound to Google's service, Safari to Apple's; privacy.html says so).
// Where the browser has no recognition (Firefox, some installed iPhone apps) no button is
// drawn; a one-line hint points to the keyboard's own microphone instead.
// Owner's iPhone, 2026-12-09: «إيقاف الاستماع» did nothing and the button stayed stuck. Apple's
// engine can hang in continuous listening: no result, no error and no end, even after stop().
// So the page never waits on the engine to come back: a press of «إيقاف الاستماع» stops it, and
// if the engine has not ended within STOP_GRACE_MS the listening is closed here (abort, keep the
// finished phrases, button back). On Apple's engine one phrase is heard per press (it ends by
// itself after a pause); listening also closes after QUIET_MS without a sign from the engine,
// after MAX_LISTEN_MS in all, and when the page is hidden. An iPhone app opened from the home
// screen gets the keyboard hint instead of the button: Apple's engine is not offered there
// reliably (WebKit bug 225298), and the keyboard's microphone is.
// Specialist review of that fix, 2026-12-09: pressing stop now shows «جارٍ الإيقاف…» at once;
// what the owner (or the page) writes in the box while listening is never overwritten: the
// listening closes and the box stays as it is; words seen in the box are kept when the page
// closes the listening itself; Android Chrome, whose continuous mode repeats phrases, hears one
// phrase per press as Apple's engine does; an error closes the listening at once; the note
// names the service the browser actually uses, before the first press; no aria-pressed on a
// button whose label already says its state, and the focus stays where the owner pressed.

export const VOICE_LANG = 'ar-SA';
export const STOP_GRACE_MS = 1500;
export const QUIET_MS = 20000;
export const MAX_LISTEN_MS = 60000;
export const VOICE_WORDS = Object.freeze({
  start: 'تكلّم بدل الكتابة',
  stop: 'إيقاف الاستماع',
  stopping: 'جارٍ الإيقاف…',
  listening: 'أستمع… تكلّم بجمل قصيرة، ثم اضغط «إيقاف الاستماع».',
  listeningOne: 'أستمع… قل جملة واحدة ثم اسكت، وأكتبها لك. للجملة التالية اضغط «تكلّم بدل الكتابة» من جديد.',
  added: 'أُضيف كلامك إلى النص. راجعه وعدّل ما تحتاج.',
  addedOne: 'أُضيفت جملتك. لجملة ثانية اضغط «تكلّم بدل الكتابة».',
  kept: 'توقّف الاستماع لأن النص في الخانة تغيّر، وبقي كما هو.',
  full: 'الخانة ممتلئة، فلم يُضف كلامك.',
  denied: 'لم يُسمح باستعمال الميكروفون. اسمح به من إعدادات المتصفح لهذا الموقع، أو استعمل زر الميكروفون في لوحة المفاتيح.',
  busy: 'تعذّر تشغيل الميكروفون. تأكّد أنه غير مستعمل في مكالمة أو تطبيق آخر، ثم جرّب مرة ثانية.',
  unavailable: 'الكتابة بالصوت غير متاحة هنا. اكتب طلبك، أو استعمل زر الميكروفون في لوحة المفاتيح.',
  nothing: 'ما وصلني كلامك هذه المرة. جرّب مرة ثانية، أو استعمل زر الميكروفون في لوحة المفاتيح.',
  offline: 'تعذّر تحويل الصوت إلى نص الآن (الاتصال). اكتب طلبك، أو استعمل زر الميكروفون في لوحة المفاتيح.',
  failed: 'تعذّر الاستماع في هذا المتصفح. اكتب طلبك، أو استعمل زر الميكروفون في لوحة المفاتيح.',
  keyboard: 'يمكنك الكتابة بصوتك من زر الميكروفون في لوحة المفاتيح.',
});
// The line under the button before the first press: who turns the voice into text.
export const voicePrivacy = service => `يحوّل متصفحك صوتك إلى نص عبر خدمة ${service}، ولا يصلنا صوتك.`;

export function recognitionOf(env = globalThis) {
  return env?.SpeechRecognition || env?.webkitSpeechRecognition || null;
}

// The text after dictation: what was there, a space where needed, then the heard words.
export function appendSpoken(text, spoken) {
  const words = String(spoken || '').replace(/\s+/g, ' ').trim();
  if (!words) return String(text || '');
  const before = String(text || '');
  if (!before.trim()) return words;
  // a new line the owner started is kept; spaces at the end become one
  const kept = before.replace(/[^\S\n]+$/, '');
  return kept + (kept.endsWith('\n') ? '' : ' ') + words;
}

// The words to show for a recognition error code (SpeechRecognitionErrorEvent.error).
export function voiceError(code) {
  if (code === 'not-allowed') return VOICE_WORDS.denied;
  if (code === 'service-not-allowed') return VOICE_WORDS.unavailable;
  if (code === 'audio-capture') return VOICE_WORDS.busy;
  if (code === 'no-speech' || code === 'aborted') return VOICE_WORDS.nothing;
  if (code === 'network') return VOICE_WORDS.offline;
  return VOICE_WORDS.failed;
}

const touchDevice = env => !!(env?.matchMedia?.('(pointer: coarse)')?.matches);
const agent = env => String(env?.navigator?.userAgent || '');
// Apple's engine: Safari on a Mac, and every browser on an iPhone or iPad (all use WebKit).
export const appleEngine = env => /^Apple/.test(String(env?.navigator?.vendor || ''));
// Android's engine: its continuous mode repeats earlier phrases, so one phrase per press there.
export const androidEngine = env => !appleEngine(env) && /Android/i.test(agent(env));
// An iPhone or iPad app opened from the home screen (not a Safari tab, not a Mac's Dock app).
export const homeScreenApp = env => appleEngine(env) && touchDevice(env) && (env?.navigator?.standalone === true
  || !!(env?.matchMedia?.('(display-mode: standalone)')?.matches));
// The service the browser sends the sound to (privacy.html names the same three).
export function speechService(env = globalThis) {
  if (appleEngine(env)) return 'Apple';
  if (/\bEdg\//.test(agent(env))) return 'Microsoft';
  return 'Google';
}

// A microphone drawn in the button's own colour (an emoji looks different on every phone).
function micIcon(doc) {
  const icon = doc.createElement('span');
  icon.className = 'acs-voice-icon';
  icon.setAttribute('aria-hidden', 'true');
  if (typeof doc.createElementNS !== 'function') { icon.textContent = '🎤'; return icon; }
  const ns = 'http://www.w3.org/2000/svg';
  const svg = doc.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({ viewBox: '0 0 24 24', width: '18', height: '18', fill: 'none', stroke: 'currentColor',
    'stroke-width': '2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', focusable: 'false' })) svg.setAttribute(k, v);
  for (const [tag, attrs] of [['rect', { x: '9', y: '3', width: '6', height: '11', rx: '3' }],
    ['path', { d: 'M5 11a7 7 0 0 0 14 0' }], ['path', { d: 'M12 18v3' }]]) {
    const part = doc.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(attrs)) part.setAttribute(k, v);
    svg.append(part);
  }
  icon.append(svg);
  return icon;
}

// Attach dictation to a <textarea>. Returns {button, note, stop, supported} or null when the
// box is missing. The box's maxlength is kept (the words past it are not added). `after`: the
// element the button and its note follow (the box itself unless it has a line under it, such
// as the description's length, which stays right under the box).
export function attachVoiceInput(box, { env = globalThis, lang = VOICE_LANG, after = null } = {}) {
  const doc = box?.ownerDocument;
  if (!doc || box.dataset.voice === 'on') return null;
  box.dataset.voice = 'on';
  const Recognition = recognitionOf(env);
  const note = doc.createElement('p');
  note.className = 'acs-voice-note';
  note.id = (box.id || 'acsVoice') + 'VoiceNote';
  // in the page from the start (a live region shown at the moment it speaks may stay silent)
  note.setAttribute('aria-live', 'polite');
  if (!Recognition || homeScreenApp(env)) {
    note.hidden = true;
    if (touchDevice(env)) { note.textContent = VOICE_WORDS.keyboard; note.hidden = false; (after || box).after(note); }
    return { button: null, note, stop() {}, supported: false };
  }
  note.textContent = voicePrivacy(speechService(env));
  const row = doc.createElement('div');
  row.className = 'acs-voice-row';
  row.id = (box.id || 'acsVoice') + 'VoiceRow';
  const button = doc.createElement('button');
  button.type = 'button';
  button.className = 'acs-voice-button';
  button.id = (box.id || 'acsVoice') + 'Voice';
  button.dataset.state = 'idle';
  button.setAttribute('aria-controls', box.id || '');
  button.setAttribute('aria-describedby', note.id);
  const label = doc.createElement('span');
  label.textContent = VOICE_WORDS.start;
  button.append(micIcon(doc), label);
  row.append(button);
  (after || box).after(row);
  row.after(note);

  // heard: the finished phrases; half: the one being said; base: the box before listening;
  // lastWritten: the box as this listening last left it (anything else means someone wrote)
  let recognition = null, heard = '', half = '', base = '', lastWritten = null, failed = null;
  let stopping = null, quiet = null, deadline = null, writing = false;
  const clock = env?.setTimeout ? env : globalThis;
  const later = (fn, ms) => clock.setTimeout(fn, ms);
  const cancel = id => { if (id) clock.clearTimeout(id); };
  const onePhrase = appleEngine(env) || androidEngine(env);
  const limit = Number(box.getAttribute('maxlength')) || Infinity;
  const say = text => { if (note.textContent !== text) note.textContent = text; };
  const show = state => {
    button.dataset.state = state;
    if (state === 'listening') button.classList.add('is-listening'); else button.classList.remove('is-listening');
    label.textContent = state === 'listening' ? VOICE_WORDS.stop : state === 'stopping' ? VOICE_WORDS.stopping : VOICE_WORDS.start;
  };
  const ours = () => box.value === lastWritten;
  const write = (finals, interim) => {
    if (!ours()) return;
    const next = appendSpoken(base, (finals + ' ' + interim).trim()).slice(0, limit);
    if (next === box.value) return;
    box.value = next;
    writing = true;
    try { box.dispatchEvent(new Event('input', { bubbles: true })); } finally { writing = false; }
    lastWritten = box.value;
  };
  const idle = () => {
    recognition = null;
    for (const id of [stopping, quiet, deadline]) cancel(id);
    stopping = quiet = deadline = null;
    show('idle');
  };
  // Close this listening here, whatever the engine does next: its later events are ignored.
  // keepHalf: the page closed it, so the words being said, already seen in the box, stay.
  const finish = (r, keepHalf = false) => {
    if (!r || recognition !== r) return;
    r.onresult = r.onerror = r.onend = r.onstart = r.onaudiostart = r.onspeechstart = null;
    try { r.abort(); } catch { /* already ended */ }
    const mine = ours();
    const spoken = (heard + ' ' + (keepHalf ? half : '')).trim();
    if (mine) write(heard, keepHalf ? half : '');
    idle();
    if (!mine) say(VOICE_WORDS.kept);
    else if (spoken) say(box.value === base ? VOICE_WORDS.full : onePhrase ? VOICE_WORDS.addedOne : VOICE_WORDS.added);
    else say(failed ? voiceError(failed) : VOICE_WORDS.nothing);
  };
  // Ask the engine to stop; if it has not ended in STOP_GRACE_MS, close it here.
  const stop = () => {
    const r = recognition;
    if (!r) return;
    if (stopping) { finish(r, true); return; } // a second press while stopping closes at once
    try { r.stop(); } catch { /* already stopped */ }
    if (recognition !== r) return;
    stopping = later(() => finish(r, true), STOP_GRACE_MS);
    show('stopping');
  };
  const alive = r => { if (recognition !== r || stopping) return; cancel(quiet); quiet = later(() => stop(), QUIET_MS); };
  doc.addEventListener?.('visibilitychange', () => { if (doc.visibilityState === 'hidden') finish(recognition, true); });
  // the owner types while listening: the listening ends and what they typed stays as it is
  box.addEventListener('input', () => { if (!writing && recognition) finish(recognition); });
  const escape = event => { if (event.key === 'Escape' && recognition) { event.preventDefault?.(); stop(); } };
  button.addEventListener('keydown', escape);
  box.addEventListener('keydown', escape);
  box.form?.addEventListener?.('submit', () => finish(recognition, true), true);
  button.addEventListener('click', () => {
    if (recognition) { stop(); return; }
    let r;
    try { r = new Recognition(); } catch { say(VOICE_WORDS.failed); return; }
    recognition = r; heard = ''; half = ''; base = box.value; lastWritten = box.value; failed = null;
    r.lang = lang;
    r.interimResults = true;
    // Apple's engine hangs in continuous listening and Android's repeats phrases: one phrase per press there
    r.continuous = !onePhrase;
    r.maxAlternatives = 1;
    r.onstart = r.onaudiostart = r.onspeechstart = () => alive(r);
    r.onresult = event => {
      if (recognition !== r) return;
      if (!ours()) { finish(r); return; } // the box changed under the listening
      alive(r);
      let finals = '', interim = '';
      for (let i = 0; i < event.results.length; i++) {
        const result = event.results[i], text = String(result?.[0]?.transcript || '').trim();
        if (!text) continue;
        if (result.isFinal) finals += (finals ? ' ' : '') + text; else interim += (interim ? ' ' : '') + text;
      }
      heard = finals; half = interim;
      write(finals, interim);
      // one phrase per press: it is heard, so the listening ends here
      if (onePhrase && finals) finish(r);
    };
    r.onerror = event => {
      if (recognition !== r) return;
      failed = event?.error || 'unknown';
      if (failed === 'no-speech') stop(); else finish(r, true);
    };
    // asked to stop (the owner, Esc or a quiet spell): the words already seen in the box stay,
    // even when the engine ends without finishing the phrase being said
    r.onend = () => { if (recognition === r) finish(r, Boolean(stopping)); };
    try { r.start(); }
    catch { idle(); say(VOICE_WORDS.failed); return; }
    if (recognition !== r) return; // the engine ended at once
    alive(r);
    deadline = later(() => stop(), MAX_LISTEN_MS);
    show('listening');
    say(onePhrase ? VOICE_WORDS.listeningOne : VOICE_WORDS.listening);
  });
  return { button, note, stop, supported: true };
}
