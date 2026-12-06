/* One rule for "was this a tap?" on the 3D canvas.

   Orbiting, panning and pinching start with the same pointerdown as a tap.
   The old check compared only where the pointer went down and where it came
   up, so a drag that wandered away and ended near its start (3 px) counted as
   a tap and opened the inspector. A gesture is a tap only when:
   - one pointer was involved (a second finger means pinch or rotate),
   - it never travelled further than the slop for its pointer type, measured
     on every move rather than only at the end, and
   - it was released within TAP_MAX_MS (a longer press is a hold, not a tap).

   The press is timed by the events' own timeStamp (when the finger or button
   went down and came up, in the performance.now() timebase), not by when their
   handlers ran. Every pointerdown asks for a frame of the 3D view, and on a slow
   device that frame can run between pointerdown and pointerup: on CI's software
   GPU a frame of the guest apartment at 1440 px took about 2 s, so an 80 ms tap
   reached its pointerup handler 2.2 s after its pointerdown handler, read as a
   hold, and the room card never opened. A phone behind a heavy frame loses the
   tap the same way. now() remains the measure for an event without a usable
   timeStamp (a synthetic event, a test). */
export const TAP_SLOP_PX = Object.freeze({mouse: 5, pen: 8, touch: 10});
export const TAP_MAX_MS = 500;

// The event's own time, or null when it has none to go by.
function stamp(e) {
  const t = Number(e && e.timeStamp);
  return Number.isFinite(t) && t > 0 ? t : null;
}

export function createTapTracker(target, {onTap = null, now = () => performance.now()} = {}) {
  let active = null, last = null;
  const slop = type => TAP_SLOP_PX[type] ?? TAP_SLOP_PX.touch;
  // Time between two moments: by the events' timeStamps when both have one,
  // otherwise by when their handlers ran.
  const between = (from, to) => from.ts !== null && to.ts !== null && to.ts >= from.ts ? to.ts - from.ts : to.t - from.t;
  function travel(e) {
    const d = Math.hypot(Number(e.clientX) - active.x, Number(e.clientY) - active.y);
    if (Number.isFinite(d)) active.travel = Math.max(active.travel, d);
    else active.invalid = true;
  }
  function down(e) {
    if (active) { active.multi = true; return; }
    if (e.isPrimary === false) return;
    if (e.button !== undefined && e.button !== 0) return;
    active = {id: e.pointerId, type: e.pointerType || 'mouse', x: Number(e.clientX), y: Number(e.clientY),
      t: now(), ts: stamp(e), travel: 0, multi: false, invalid: false};
  }
  function move(e) { if (active && e.pointerId === active.id) travel(e); }
  function up(e) {
    if (!active || e.pointerId !== active.id) return;
    travel(e);
    const g = active; active = null;
    const at = {t: now(), ts: stamp(e)};
    const tap = !g.multi && !g.invalid && g.travel <= slop(g.type) && between(g, at) <= TAP_MAX_MS;
    last = {tap, x: Number(e.clientX), y: Number(e.clientY), ...at};
    if (tap && typeof onTap === 'function') onTap(e);
  }
  function cancel() { active = null; last = {tap: false, x: NaN, y: NaN, t: now(), ts: null}; }
  target.addEventListener('pointerdown', down, {passive: true});
  target.addEventListener('pointermove', move, {passive: true});
  target.addEventListener('pointerup', up, {passive: true});
  target.addEventListener('pointercancel', cancel, {passive: true});
  return {
    /* For a click listener: true only if the click ends the tap just recorded. */
    wasTap(clickEvent) {
      const g = last; last = null;
      return !!g && g.tap && between(g, {t: now(), ts: stamp(clickEvent)}) < 1000 &&
        Math.hypot(Number(clickEvent.clientX) - g.x, Number(clickEvent.clientY) - g.y) <= 12;
    },
    destroy() {
      target.removeEventListener('pointerdown', down);
      target.removeEventListener('pointermove', move);
      target.removeEventListener('pointerup', up);
      target.removeEventListener('pointercancel', cancel);
    },
  };
}
