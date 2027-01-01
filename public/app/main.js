/* ACS entry. Account review is lightweight and owns no legacy WebGL context.
   Local guest/test modules are declared in tools/frontend_local.txt and loaded
   by ui/local-studio-entry.mjs only. Optional local panels remain declared in
   tools/frontend_lazy.txt. Graph guards verify both routes and their ordering. */
import './shared-state.js';
import './late-bindings.js';
/* First-party journey events (review finding 22): the six steps, no third party. */
import './core/journey.mjs';
/* Register the 2D project lifecycle before legacy WebGL initialization.
   A device without WebGL must retain review, approval and file export. */
import './core/plan-review-packet.mjs';
/* The delivered files' checks (receipt, hashes, model JSON), shared by the account and the studio (owner 2026-12-17). */
import './core/approved-files.mjs';
import './core/plan-labels.mjs';
/* The streets a design records, one reading for the account's page and every viewer. */
import './core/site-streets.mjs';
/* Room sizes are clear between the wall faces unless said centreline (owner 2026-12-01). */
import './core/room-shape.mjs';
import './core/room-dimensions.mjs';
/* How high walls, slabs and roofs stand, one rule with the server's files (audit 2026-12-25). */
import './core/storey-geometry.mjs';
import './core/site-reading.mjs';
import './core/stair-words.mjs';
/* Which room a written edit means, asked on the page before the paid request (launch round 4). */
import './core/chat-target.mjs';
/* The 3D viewer route (ui/approved-viewer.mjs, its realism layer, album views
   and frame bounds, and three.js under them) is not imported here: ui/connected-workspace.mjs
   loads it with import() when 3D is opened, so a failed load of three cannot stop
   sign-in, 2D review, approval or file export (tools/frontend_viewer.txt). */
import './generated/requirement-metrics.mjs';
/* What ACS does not draw yet, as the server reads it (B6, acs_brief_check.UNSUPPORTED_WORDS). */
import './generated/unsupported-words.mjs';
/* The building type, read as the server reads it from the one registry (acs_programs.json). */
import './generated/building-words.mjs';
import './core/building-type.mjs';
import './core/brief-program.mjs';
import './core/household.mjs';
import './core/said-parts.mjs';
import './core/brief-decisions.mjs';
import './ui/guest-brief-transfer.mjs';
import './ui/brief-decisions.mjs';
import './core/residential-program.mjs';
import './core/plot-rules.mjs';
import './core/said-counts.mjs';
import './core/typed-lines.mjs';
import './core/floor-program.mjs';
/* What step 1 keeps for a project: its draft's parts and its boxes' blank values. */
import './ui/step-one.mjs';
import './ui/residential-options.mjs';
/* The review's words before the plot rules, which name the building type's findings with them (B7). */
import './ui/review-words.mjs';
import './ui/plot-rules.mjs';
import './ui/brief-review.mjs';
import './ui/building-type.mjs';
import './core/brief-reader.mjs';
import './ui/brief-reader.mjs';
import './ui/file-names.mjs';
import './ui/plan-upload.mjs';
/* The line of a refused paid start, asked again every 30 s (FB-02): before its two users. */
import './ui/spend-wait.mjs';
import './ui/photoreal.mjs';
import './ui/voice-input.mjs';
import './ui/design-status.mjs';
import './ui/type-scope.mjs';
import './ui/reference-consent.mjs';
import './ui/not-done.mjs';
/* The account an email link opened, named once when it is the one in use. */
import './ui/link-account.mjs';
import './ui/design-start.mjs';
/* The member's model in the visitor's studio on this page (owner 2026-12-17, one engine);
   it loads no studio module itself: ui/local-studio-entry.mjs owns that route. Its panel's
   «مشروعي» (the project's review, versions, approval, edit, files and photo) comes first. */
/* What is open in a part of the page that goes off screen is closed first. */
import './ui/dialogs.mjs';
import './ui/member-studio-panel.mjs';
import './ui/member-studio.mjs';
/* The failure card's words and FB-15's «needs repair» card, split out under the cap. */
import './ui/failure-words.mjs';
/* FB-35: what ACS repaired by itself in a version, beside its review, split out under the cap. */
import './ui/repair-record.mjs';
/* What was read in his words and is not in the plan, asked once in the approval card. */
import './ui/approval-differences.mjs';
/* The design's assumptions card and its notes in another language (D3-02). */
import './ui/assumption-notes.mjs';
/* The designer's report on the page, in the owner's words. */
import './ui/design-report.mjs';
/* The ready designs of «ابدأ بمثال», and the way back to a design left running. */
import './ui/ready-examples.mjs';
/* What stands on the land and a roof's edge on the 2D plan, split out under the cap. */
import './ui/site-drawing.mjs';
import './ui/connected-workspace.mjs';
/* Expose server-held stable nested locks (racks/docks/lanes/cores/etc.) through
   the same single entry; lock authority remains in the canonical command path. */
import './ui/connected-semantic-locks.mjs';
/* Local preview owns the legacy renderer; account entry never initializes it. */
import './ui/local-studio-entry.mjs';
