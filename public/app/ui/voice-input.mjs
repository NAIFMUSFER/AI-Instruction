// Speaking instead of typing (launch goal «الكلام», 2026-12-09): a microphone button beside a
// text box. The browser's own speech recognition turns the words into text, in Saudi Arabic
// by default; the text lands in the box as if typed, and nothing is sent until the owner
// presses the form's own button. ACS never receives the sound: only the text the browser
// writes (Chrome sends the sound to Google's service, Safari to Apple's; privacy.html says so).
// Where the browser has no recognition (Firefox, some installed iPhone apps) no button is
// drawn; a one-line hint points to the keyboard's own microphone instead.

export const VOICE_LANG = 'ar-SA';
export const VOICE_WORDS = Object.freeze({
  start: 'تكلّم بدل الكتابة',
  stop: 'إيقاف الاستماع',
  listening: 'أستمع… تكلّم بجمل قصيرة، ثم اضغط «إيقاف الاستماع». يحوّل متصفحك صوتك إلى نص (عبر خدمة Google أو Apple)، ولا يصلنا إلا النص.',
  added: 'أُضيف كلامك إلى النص. راجعه قبل الإرسال.',
  heard: 'سمعت: ',
  denied: 'لم يُسمح باستعمال الميكروفون. اسمح به من إعدادات المتصفح لهذا الموقع، أو استعمل زر الميكروفون في لوحة المفاتيح.',
  nothing: 'لم أسمع كلامًا. اضغط الزر وتكلّم مرة أخرى.',
  offline: 'تعذّر تحويل الصوت إلى نص الآن (الاتصال). اكتب طلبك، أو استعمل زر الميكروفون في لوحة المفاتيح.',
  failed: 'تعذّر الاستماع في هذا المتصفح. اكتب طلبك، أو استعمل زر الميكروفون في لوحة المفاتيح.',
  keyboard: 'تقدر تكتب بصوتك من زر الميكروفون في لوحة مفاتيح جوالك.',
});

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
  if (code === 'not-allowed' || code === 'service-not-allowed' || code === 'audio-capture') return VOICE_WORDS.denied;
  if (code === 'no-speech' || code === 'aborted') return VOICE_WORDS.nothing;
  if (code === 'network') return VOICE_WORDS.offline;
  return VOICE_WORDS.failed;
}

const touchDevice = env => !!(env?.matchMedia?.('(pointer: coarse)')?.matches);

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
  note.setAttribute('aria-live', 'polite');
  note.hidden = true;
  if (!Recognition) {
    if (touchDevice(env)) { note.textContent = VOICE_WORDS.keyboard; note.hidden = false; (after || box).after(note); }
    return { button: null, note, stop() {}, supported: false };
  }
  const row = doc.createElement('div');
  row.className = 'acs-voice-row';
  row.id = (box.id || 'acsVoice') + 'VoiceRow';
  const button = doc.createElement('button');
  button.type = 'button';
  button.className = 'acs-voice-button';
  button.id = (box.id || 'acsVoice') + 'Voice';
  button.setAttribute('aria-pressed', 'false');
  button.setAttribute('aria-controls', box.id || '');
  button.setAttribute('aria-describedby', note.id);
  const icon = doc.createElement('span');
  icon.className = 'acs-voice-icon';
  icon.setAttribute('aria-hidden', 'true');
  icon.textContent = '🎤';
  const label = doc.createElement('span');
  label.textContent = VOICE_WORDS.start;
  button.append(icon, label);
  row.append(button);
  (after || box).after(row);
  row.after(note);

  let recognition = null, heard = '', base = '', failed = null;
  const limit = Number(box.getAttribute('maxlength')) || Infinity;
  const say = text => { note.textContent = text; note.hidden = !text; };
  const write = (finals, interim) => {
    const next = appendSpoken(base, (finals + ' ' + interim).trim()).slice(0, limit);
    if (next !== box.value) {
      box.value = next;
      box.dispatchEvent(new Event('input', { bubbles: true }));
    }
  };
  const idle = () => {
    recognition = null;
    button.setAttribute('aria-pressed', 'false');
    button.classList.remove('is-listening');
    label.textContent = VOICE_WORDS.start;
  };
  const stop = () => { try { recognition?.stop(); } catch { /* already stopped */ } };
  button.addEventListener('click', () => {
    if (recognition) { stop(); return; }
    let r;
    try { r = new Recognition(); } catch { say(VOICE_WORDS.failed); return; }
    recognition = r; heard = ''; base = box.value; failed = null;
    r.lang = lang;
    r.interimResults = true;
    r.continuous = true;
    r.maxAlternatives = 1;
    r.onresult = event => {
      let finals = '', interim = '';
      for (let i = 0; i < event.results.length; i++) {
        const result = event.results[i], text = result?.[0]?.transcript || '';
        if (result.isFinal) finals += (finals ? ' ' : '') + text.trim(); else interim += text;
      }
      heard = finals;
      write(finals, interim.trim());
      say(VOICE_WORDS.heard + (finals + ' ' + interim).trim());
    };
    r.onerror = event => { failed = event?.error || 'unknown'; say(voiceError(failed)); };
    r.onend = () => {
      if (recognition !== r) return;
      // what was only half heard when the listening ended is dropped: the finished phrases stay
      write(heard, '');
      idle();
      if (heard) say(VOICE_WORDS.added);
      else say(failed ? voiceError(failed) : VOICE_WORDS.nothing);
      box.focus({ preventScroll: true });
    };
    try { r.start(); }
    catch { idle(); say(VOICE_WORDS.failed); return; }
    button.setAttribute('aria-pressed', 'true');
    button.classList.add('is-listening');
    label.textContent = VOICE_WORDS.stop;
    say(VOICE_WORDS.listening);
  });
  return { button, note, stop, supported: true };
}
