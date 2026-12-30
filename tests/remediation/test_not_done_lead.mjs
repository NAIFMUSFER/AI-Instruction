import assert from 'node:assert/strict';
import {NOT_DONE_LEAD, NOT_READ_LEAD, fillNotDone, notDoneLead, unverifiedLead, pendingLead} from '../../public/app/ui/not-done.mjs';

// FB-06 (D1-12): a size or area that no row read is listed with the rows ACS does not draw
// (acs_brief_check.unread_items, test_unread_phrases.py). The lead then says «أو لم نقرأه آليًا»,
// and only when such an item is in the list.
const el = () => ({textContent: '', hidden: true, ownerDocument: {createElement: () => ({textContent: ''})}, replaceChildren() {}});
const lead = items => {
  const card = el(), paid = el();
  fillNotDone(el(), card, el(), items, NOT_DONE_LEAD);
  fillNotDone(el(), paid, el(), items, notDoneLead);
  return {card: card.textContent, paid: paid.textContent};
};

const plain = lead([{label: 'سقف جملون', shown: 'x'}]);
assert.equal(plain.card, NOT_DONE_LEAD);
assert.equal(plain.paid, 'في طلبك ما لا نرسمه بعد (1)، وننفّذ الباقي. لا يمنعك هذا من اعتماد التصميم، ويمكنك تعديل طلبك قبل البدء:');

const unread = lead([{label: 'سقف جملون', shown: 'x'}, {label: 'غرفة عمال 3 × 4 م', shown: 'y', unread: true}]);
assert.equal(unread.card, NOT_READ_LEAD);
assert.equal(unread.paid, 'في طلبك ما لا نرسمه بعد أو لم نقرأه آليًا (2)، وننفّذ الباقي. لا يمنعك هذا من اعتماد التصميم، ويمكنك تعديل طلبك قبل البدء:');
console.log('PASS: the lead names what was not read only when such an item is listed');

assert.match(unverifiedLead(2), /مسودة/);
assert.match(unverifiedLead(1,true), /لم نقرأه/);
assert.doesNotMatch(unverifiedLead(1), /لا يمنعك/);
assert.match(unverifiedLead(1), /إلا بإقرارك/);
assert.match(pendingLead, /قبل الاعتماد/);
