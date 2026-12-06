// "Was this a tap?" on the 3D canvas (public/app/ui/tap-gesture.mjs), Node only: no browser.
// The press is timed by the events' own timeStamp, not by when their handlers ran. On CI's
// software GPU a frame of the guest apartment at 1440 px took about 2 s; every pointerdown asks
// for a frame, so the frame could run between pointerdown and pointerup. Timed by the handlers,
// an 80 ms tap read as a 2.2 s hold and the room card never opened (public apartment journey,
// riyadh-20x25 at 1440 px, 2026-12-02 and 2026-12-04). The hold rule and the slop rule are
// unchanged: a press whose events are 900 ms apart is still a hold.
import assert from 'node:assert/strict';
import {createTapTracker, TAP_MAX_MS, TAP_SLOP_PX} from '../../public/app/ui/tap-gesture.mjs';

assert.equal(TAP_MAX_MS, 500, 'a press longer than half a second is a hold');
assert.deepEqual({...TAP_SLOP_PX}, {mouse: 5, pen: 8, touch: 10}, 'the slop for each pointer type');

// A canvas stand-in and a clock that the test moves: clock.now is when a handler runs.
function rig() {
  const listeners = {}, clock = {now: 1000}, taps = [];
  const target = {
    addEventListener(type, fn) { (listeners[type] ||= []).push(fn); },
    removeEventListener(type, fn) { listeners[type] = (listeners[type] || []).filter(f => f !== fn); },
  };
  const tracker = createTapTracker(target, {onTap: e => taps.push(e), now: () => clock.now});
  const fire = (type, e) => { for (const fn of listeners[type] || []) fn(e); };
  const ev = (over = {}) => ({pointerId: 1, pointerType: 'mouse', isPrimary: true, button: 0, clientX: 100, clientY: 100, ...over});
  return {clock, taps, tracker, listeners,
    // A press: pointerdown handled at the clock's time, then `handlers` ms later its pointerup.
    press({down = {}, up = {}, moves = [], handlers = 80} = {}) {
      fire('pointerdown', ev(down));
      for (const m of moves) fire('pointermove', ev(m));
      clock.now += handlers;
      const e = ev(up);
      fire('pointerup', e);
      return e;
    },
    fire, ev};
}

// ------------------------------------------- a slow frame between press and release ----
{
  const r = rig();
  // The finger was down 100 ms; a 900 ms frame ran before the pointerup handler.
  r.press({down: {timeStamp: 5000}, up: {timeStamp: 5100}, handlers: 900});
  assert.equal(r.taps.length, 1, 'a 100 ms tap whose pointerup handler waited behind a 900 ms frame is a tap');
}
{
  const r = rig();
  // The journey's case on CI: an 80 ms press, a 2.2 s frame between the handlers.
  const up = r.press({down: {timeStamp: 12000}, up: {timeStamp: 12080}, handlers: 2255});
  assert.equal(r.taps.length, 1, 'an 80 ms press behind a 2.2 s frame is a tap');
  assert.equal(r.taps[0], up, 'onTap receives the pointerup event');
}
{
  const r = rig();
  // Held 900 ms by the events' times, though both handlers ran within 100 ms (the
  // pointerdown handler waited behind a frame): a hold, not a tap.
  r.press({down: {timeStamp: 5000}, up: {timeStamp: 5900}, handlers: 100});
  assert.equal(r.taps.length, 0, 'a press 900 ms long by its events is a hold, whenever its handlers ran');
}
{
  const r = rig();
  r.press({down: {timeStamp: 5000}, up: {timeStamp: 5900}, handlers: 900});
  assert.equal(r.taps.length, 0, 'a 900 ms press is a hold');
  r.press({down: {timeStamp: 7000}, up: {timeStamp: 7000 + TAP_MAX_MS}, handlers: 3000});
  assert.equal(r.taps.length, 1, 'exactly TAP_MAX_MS by the events is still a tap');
  r.press({down: {timeStamp: 9000}, up: {timeStamp: 9000 + TAP_MAX_MS + 1}, handlers: 10});
  assert.equal(r.taps.length, 1, 'one millisecond past TAP_MAX_MS by the events is a hold');
}

// ------------------------------------- events without a usable timeStamp: handler time ----
for (const [name, stamps] of [['none', {}], ['NaN', {timeStamp: NaN}], ['zero', {timeStamp: 0}],
  ['a string', {timeStamp: 'soon'}]]) {
  const r = rig();
  r.press({down: stamps, up: stamps, handlers: 100});
  assert.equal(r.taps.length, 1, `timeStamp ${name}: 100 ms between the handlers is a tap`);
  r.press({down: stamps, up: stamps, handlers: 900});
  assert.equal(r.taps.length, 1, `timeStamp ${name}: 900 ms between the handlers is a hold`);
}
{
  const r = rig();
  // Only one of the two events carries a time: the handlers' times decide.
  r.press({down: {timeStamp: 5000}, up: {}, handlers: 900});
  r.press({down: {}, up: {timeStamp: 5000}, handlers: 900});
  assert.equal(r.taps.length, 0, 'with one timeStamp missing, 900 ms between the handlers is a hold');
  // A release stamped before its press is not trusted: the handlers' times decide.
  r.press({down: {timeStamp: 5000}, up: {timeStamp: 4000}, handlers: 900});
  assert.equal(r.taps.length, 0, 'a release stamped before its press falls back to the handlers');
  r.press({down: {timeStamp: 5000}, up: {timeStamp: 4000}, handlers: 100});
  assert.equal(r.taps.length, 1);
}

// ---------------------------------------------------------- the slop rule is unchanged ----
for (const [type, px] of Object.entries(TAP_SLOP_PX)) {
  const r = rig(), stamps = {down: {pointerType: type, timeStamp: 100}, up: {pointerType: type, timeStamp: 180}};
  r.press({...stamps, moves: [{pointerType: type, clientX: 100 + px + 1, clientY: 100}], handlers: 900});
  assert.equal(r.taps.length, 0, `${type}: wandering ${px + 1} px and back is a drag, even behind a slow frame`);
  r.press({...stamps, up: {pointerType: type, timeStamp: 180, clientX: 100 + px}, handlers: 900});
  assert.equal(r.taps.length, 1, `${type}: ${px} px is still a tap`);
}

// ---------------------------- an orbit leaves nothing behind; a second finger is a pinch ----
{
  const r = rig();
  // The journey's orbit: a 28 px drag; then, later, the room tap.
  r.press({down: {timeStamp: 1000}, moves: [{clientX: 114, clientY: 95}], up: {timeStamp: 1600, clientX: 128, clientY: 90}, handlers: 600});
  assert.equal(r.taps.length, 0, 'the orbit drag is not a tap');
  r.clock.now += 15000;
  r.press({down: {timeStamp: 17000}, up: {timeStamp: 17080}, handlers: 2200});
  assert.equal(r.taps.length, 1, 'the first tap after an orbit is a tap: the drag left no gesture open');

  r.fire('pointerdown', r.ev({pointerType: 'touch', timeStamp: 20000}));
  r.fire('pointerdown', r.ev({pointerType: 'touch', pointerId: 2, isPrimary: false, timeStamp: 20010}));
  r.fire('pointerup', r.ev({pointerType: 'touch', timeStamp: 20080}));
  assert.equal(r.taps.length, 1, 'two fingers are a pinch, not a tap');
  r.fire('pointerdown', r.ev({timeStamp: 21000}));
  r.fire('pointercancel', r.ev({timeStamp: 21010}));
  r.fire('pointerup', r.ev({timeStamp: 21050}));
  assert.equal(r.taps.length, 1, 'a cancelled press is not a tap');
  r.press({down: {timeStamp: 22000}, up: {timeStamp: 22080}});
  assert.equal(r.taps.length, 2, 'after a pinch and a cancel, a tap is a tap again');
}

// ------------------------------------------------------ the click check (wasTap) ----
{
  const r = rig();
  r.press({down: {timeStamp: 5000}, up: {timeStamp: 5080}, handlers: 2200});
  // A frame ran between the pointerup handler and the click handler: the click's own time decides.
  r.clock.now += 1500;
  assert.equal(r.tracker.wasTap(r.ev({timeStamp: 5080})), true, 'the click of a tap, handled behind a slow frame, ends that tap');
  assert.equal(r.tracker.wasTap(r.ev({timeStamp: 5080})), false, 'one tap answers one click');
  r.press({down: {timeStamp: 8000}, up: {timeStamp: 8080}});
  assert.equal(r.tracker.wasTap(r.ev({timeStamp: 9200})), false, 'a click 1.1 s after the tap is not its click');
  r.press({down: {timeStamp: 10000}, up: {timeStamp: 10080}});
  assert.equal(r.tracker.wasTap(r.ev({timeStamp: 10080, clientX: 120})), false, 'a click 20 px away is not the tap\'s click');
  r.press({down: {timeStamp: 11000}, up: {timeStamp: 11900}, handlers: 100});
  assert.equal(r.tracker.wasTap(r.ev({timeStamp: 11900})), false, 'the click that ends a hold is not a tap');
  r.press({down: {}, up: {}, handlers: 100});
  r.clock.now += 1200;
  assert.equal(r.tracker.wasTap(r.ev({})), false, 'without timeStamps, a click handled 1.2 s after the tap is not its click');
  r.tracker.destroy();
  assert.ok(Object.values(r.listeners).every(list => list.length === 0), 'destroy removes every listener');
}

console.log('PASS test_tap_gesture: the press is timed by its events (an 80 ms tap behind a 2.2 s frame is a tap; a 900 ms press is a hold), handler time without timeStamps, slop, pinch, cancel and click unchanged');
