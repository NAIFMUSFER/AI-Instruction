# Step 1 as it will be built (lead engineer, 27 Dec 2026). Replaces section 4.5 and "Step 1" of DESIGN_reading.md

Measured today on 330 invented descriptions with their labelled facts and a right building for each (harness/): **78 right buildings are stopped** (37 refused before the start, 43 at the review;
70 of them a fault of reading). The reader gets 32 % of the facts right, 3 % wrong, leaves 65 % out. So a reading may inform; it may not decide.

## The rule (one sentence)
**What he put in a box, pressed or decided HOLDS. What a machine read in his sentences is, when the plan measurably differs, ASKED ONCE before approval. Everything else is TOLD.**
- HOLDS: rows whose source is a box, a table line or a press: `brief:form`, `brief:selected-option`, `brief:program`, `brief:villa-program`, `review:owner`, `designer:building`. Exactly as today.
- ASKED: a measured difference that rests on words (`brief:text`, no source, `chat:edit`, or a check that reads the description itself). It never makes approval impossible; it makes approval need his look.
- TOLD: what is not measured, and what the AI judge called "misread" with his words and a reason.
Life safety, geometry, access, stairs and type rules that do not rest on words are untouched.

## Release A: the review (server + the approval box)
A0. Bug, first commit: the type he chose is forgotten when a paid design is admitted (`acs_designer_workspace.py` ~1570 and ~3127 build the admission without `building_type`; `acs_workspace_service.py` ~2471 then reads the type from the words and refuses
    TRIAL_TYPE_CLOSED). Pass it on; `refuse_closed_head` (~1367) uses the version's chosen or drawn type before the words.
A1. A finding that rests on words carries `"asked": <key>`; key = first 16 hex of sha256(code + requirement_id + room_ref + message). The message holds the number asked and the number drawn, so a line that changes is asked again.
    Producers: `acs_brief_check.check` (every mismatch of a words row; the fleet check; a mandatory clear height that cannot be measured; «مقاس مقترح» of a words row), `acs_plan_review._program` (storeys and land from a words row), `UNASKED_*` with `ruled_out`,
    `SITE_BOUNDARY_*`, `SITE_GATES_*`, `SITE_STALL_COUNT` where the wanted number comes from the description, `WAREHOUSE_DOCKS_FEWER_THAN_STATED` and the truck length when they come from words, and the villa and plot findings that words turn from advice into a stop
    (`VILLA_MAJLIS_FAR`, `VILLA_GUEST_WC_MISSING`, `VILLA_KITCHEN_INTERIOR`, `PLOT_ZONING_*`, landing). The same thing said by two checks is one line.
A2. `PlanWorkspace.review` returns `asked` (a list) beside `issues`. `can_approve` = nothing in `issues` and the scopes pass, as now (an asked line does not fail a scope). `approve(..., acknowledge_unmet=[keys])` refuses with
    `UNMET_ACKNOWLEDGEMENT_REQUIRED` unless the keys given cover every asked line of this version. An approved version is never judged again.
A3. Everything BEFORE approval keeps measuring as today: `blocking_issues()` in the service returns issues + asked, so free repairs, the paid correction, the judge and "a correction may not lose what he asked for" compare the same set as now. Only two things differ:
    `blocking_list` marks an asked line as his own free decision (`decision`), so a quick design with only asked lines is saved as "waits for you" and not as failed; and the job card says so.
A4. The judge: rule 5 "in doubt write right" becomes "in doubt write unsure". Every words row is put to it (no `_READ_METRICS` limit). "misread" → told. "unsure" → asked, not sent to the paid correction. "right" → asked, sent to the correction, and said first. Kept on the version. For a thing he ruled out, "misread" leaves the line asked.
    `_judged` must not throw a judgement away because a twin of an excused line appears.
A5. The page (step 4, above the two controls of approval), only when there is a line:
    > **قبل الاعتماد** — أشياء في وصفك لا نجدها في التصميم كما قرأناها:
    > • «نص كلامه» — في التصميم: كذا.
    > ☐ رأيتها، وأعتمد التصميم كما هو
    A thing he ruled out («بدون مسبح») and a clear size drawn smaller than he wrote have their own tick on their own line; the common tick covers the rest. Beside a line stays the present «اطلب إصلاحها بالكتابة». «غيّر طلبي إلى ما في التصميم» stays for rows that HOLD.
    The words must be honest: the machine may have misread him, and the note says which of his words it rests on.
A6. The handed-over files must not be silent: what he approved although the plan differs is listed as «لم يُنفَّذ من طلبك، واعتمدته كذلك» in the notes the files already carry (find the cheapest place; no new sheet).
Not in this step: «لم أقصد هذا» and «هذا ما أردته» as commands (the list before the start, step 3, is where he corrects a reading); the judge's own "unmet" demands stay told as today.

## Release B: before the start, and typed values that lose to a reading
B1. No start is refused because of a reading, on the designer's path or the quick one: `plot_conflict`, `extra_level_conflict`, `fit_refusal`, `field(s)_conflict` compare typed values with typed values; where only a reading differs it is told in the confirmation, and the box wins. The quick generator honours `as_written` like the designer.
    `details_question` is asked only when the description really holds nothing (no number, no storey, room, flat or area word of ACS's own tables); 26 of the 78 are this one. A closed type (clinics) is refused only when he chose it or the words name nothing else; otherwise he is asked with one press.
B2. A typed value always gives a `brief:form` row, also when his words say the same or something else (today the typed row is dropped and the misreading becomes the requirement: `core/brief-program.mjs` ~3158). The server keeps the typed row.
    Other boxes of a full design (table, villa, flats) that travel only as sentences are asked lines for now; to make them hold they must travel as rows: do it if small, else name it for step 3.
B3. The designer is told as "held" only typed values; a reading is told as «قرأ النظام في الوصف … فاحسمها من الوصف كله», never as an order (`accepted_doubts`, `acs_brief_frame.frame`, the "prose wins over the form" line).
B4. `acs_plot_rules._from_brief` never fills a box as `user`: a read value is marked read.
B5. A written edit replaces a typed row only when the new plan does what the words say; if the plan still keeps the typed value, the typed row stays and the edit's words are an asked line (`follow_chat_request`).

## Proof
harm.py: right buildings stopped 78 → only the fair ones (closed clinics he chose, a building rule); the number that carry an asked line is reported (that is the price: one tick). mirror.py: every break stopped today is asked or stopped after, none silent. review_compare on 219 synthetic buildings: no new stop. Planted misreadings of every metric on every path stop nothing.
Typed twins of the same still stop.
