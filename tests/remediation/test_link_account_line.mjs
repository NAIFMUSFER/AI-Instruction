import assert from 'node:assert/strict';
import {linkedAccountLine} from '../../public/app/ui/link-account.mjs';

// Check of the audit's repairs, 25 Dec 2026: a link opened one account, the person signed in
// with another, and the workspace could still say «دخلت من الرابط بحساب» with the first. The
// sign-in controller leaves the id of the account a link opened (test_auth_session.js); the
// workspace speaks only when that account is the one open here, and once.
const READY='مشروعك جاهز.', LINKED={id:'user-b',email:'sender@example.test'}, OWN={id:'user-a',email:'a@example.test'};
const tab=mark=>{const kept=new Map(mark?[['acs_link_account',mark]]:[]);
  globalThis.sessionStorage={getItem:k=>kept.get(k)??null,removeItem:k=>kept.delete(k)};return kept;};

tab('user-b');
assert.equal(linkedAccountLine(LINKED,READY),'دخلت من الرابط بحساب \u2068sender@example.test\u2069. '+READY);
assert.equal(linkedAccountLine(LINKED,READY),'','said once');
console.log('PASS the account a link opened is named once, before the workspace\'s own line');

const kept=tab('user-b');
assert.equal(linkedAccountLine(OWN,READY),'','another account is open');
assert.equal(kept.size,0,'the mark does not wait for a later sign-in');
assert.equal(linkedAccountLine(LINKED,READY),'');
console.log('PASS an account the link did not open is never called by it');

tab(null);
assert.equal(linkedAccountLine(LINKED,READY),'','an ordinary sign-in');
tab('user-b');assert.equal(linkedAccountLine(undefined,READY),'');
tab('user-b');assert.match(linkedAccountLine({id:'user-b',email:''},READY),/بلا بريد/);
globalThis.sessionStorage={getItem(){throw new Error('blocked');},removeItem(){}};
assert.equal(linkedAccountLine(LINKED,READY),'','a browser that blocks storage says nothing');
console.log('PASS no link, no account and no storage say nothing');
