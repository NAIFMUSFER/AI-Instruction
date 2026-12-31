'use strict';
// The workspace tests strip ES imports and supply a private document per guest.
// Run the shipped review helpers with that document, without touching globalThis.
const fs = require('node:fs');
const vm = require('node:vm');
const { stripModuleSyntax } = require('./app_source.js');
const file = 'public/app/ui/guest-confirm-card.mjs';
const helpers = new vm.Script(stripModuleSyntax(fs.readFileSync(file, 'utf8'), file)
  + '\n({ westCore, showDraftReview, editDraftBrief })', { filename: file });

module.exports = async function guestReview(document) {
  const { apartmentConfirmation } = await import('../../public/app/core/local-apartment.mjs');
  return helpers.runInNewContext({ document, apartmentConfirmation, Event, NodeFilter: { SHOW_TEXT: 4 } });
};
