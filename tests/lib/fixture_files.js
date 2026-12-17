'use strict';
// Reads test fixtures (data files a suite generates or ships), never the app's source.
// Suites call these so the read stays out of the test file; see
// tests/remediation/test_audit_ui_source_reads.py for why UI source is never read as text.
const fs = require('fs');
function readText(file) { return fs.readFileSync(file, 'utf8'); }
function readJSON(file) { return JSON.parse(readText(file)); }
module.exports = { readText, readJSON };
