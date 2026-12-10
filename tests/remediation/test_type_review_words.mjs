// Plan B7: the building type's rules (acs_type_review, the review's scope "type_rules")
// are named on the page in plain Arabic. Every code the review shows (acs_type_review.json
// "blocking" and "advisory") has a title in ui/review-words.mjs, which plot-rules.mjs adds to
// the workspace's issue names; a shadow code is never shown and has none. The review side is
// test_type_review.py.
import assert from 'node:assert/strict';
import {TYPE_ISSUE_NAMES, TYPE_SCOPE_NAMES} from '../../public/app/ui/review-words.mjs';
import spec from '../../acs_type_review.json' with {type: 'json'};

const shown = [...spec.blocking, ...spec.advisory].sort();
const plain = text => /[؀-ۿ]/.test(text) && !/[A-Za-z0-9٠-٩۰-۹_]/.test(text);

assert.deepEqual(Object.keys(TYPE_ISSUE_NAMES).sort(), shown, 'one title for each code the review shows, no other');
for (const code of Object.keys(spec.shadow_reasons)) assert.equal(TYPE_ISSUE_NAMES[code], undefined, code + ' is never shown');
for (const [code, name] of Object.entries(TYPE_ISSUE_NAMES)) assert.ok(plain(name), code + ': ' + name);
assert.equal(new Set(Object.values(TYPE_ISSUE_NAMES)).size, shown.length, 'no two codes share a title');
console.log('PASS: ' + shown.length + ' type rules named in plain Arabic, none for a shadow code');

assert.deepEqual(TYPE_SCOPE_NAMES, {type_rules: 'قواعد نوع المبنى'});
console.log('PASS: the scope reads «قواعد نوع المبنى»');
