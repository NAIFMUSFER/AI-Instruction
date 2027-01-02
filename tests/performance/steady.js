'use strict';
/* A reading taken while the graphics context was lost measures nothing: the page draws no more, so its frames come at the
   screen's own pace whatever the load (GitHub, 2 January 2027: 60.1 and 60.2 frames a second, one context lost). Such a
   reading is thrown away and taken again on a fresh page, a few times at most. One without a loss is never repeated,
   whatever it says, and when every try lost its context the last one is reported as it is: the checks then fail on it. */
module.exports = async function steady(measure, tries = 3) {
  for (let n = 1; ; n++) {
    const reading = await measure();
    const lost = !!(reading && reading.counters && reading.counters.context_lost_events > 0);
    if (!lost || n >= tries) return { ...reading, readings_taken: n };
  }
};
