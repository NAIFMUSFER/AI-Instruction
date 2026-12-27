# Release A as it is built (lead engineer, 27 Dec 2026). Replaces STEP1.md wherever they differ. The three critics' reports are merged here.

## The rule
**What he put in a box, pressed or decided HOLDS. What a machine read in his sentences is, when the plan measurably differs, ASKED ONCE before approval. The rest is TOLD.**
Life safety, geometry, access, stairs, exits and type rules that do not rest on his words stay as they are. No word rule is added in this release. No AI request is added.

## A1. The mark: an asked finding stays where it is, only marked
A finding that rests on words read by a machine **stays in the review's `issues` with severity "error"** and carries one more key, `ask`:
```
"ask": {"said": str|None, "understood": str|None, "drawn": str|None, "own": bool, "size": bool, "edit": bool, "held_out": bool}
```
So every reader that counts `issues` (acs_plan_voids._blocking, acs_shape_apply, the free repairs, added_findings, clear_sizes_version, view, blocking_issues, tools) keeps working unchanged. There is NO second list in the report.
- `said`: his own words around the thing, at most 60 characters, cut at word ends; only when they are really his words in the description. None for a row from a written edit (its evidence is a sentence ACS wrote) and for a check with no row.
- `understood`: what the machine understood, short, no «طلبتَ»: «5 غرف نوم», «8 × 6 م صافيًا», «سور حول الأرض», «بوابتان للسيارات». Never empty when `said` is None.
- `drawn`: what the plan has, short: «4», «6.5 × 5.4 م», «مسبح», «لا سور», «3 في كل دور» (never «3، 3، 3، 3»). For a room size: the nearest room only, no axis sizes. Never empty.
- `own`: this line needs its own tick: a thing he ruled out (metrics stated_space_absent and stated_level_max, UNASKED_* with ruled_out, SITE_BOUNDARY_UNWANTED), a wanted number of 0, a storey count, and a row from his own written edit.
- `size`: a clear size drawn smaller than he wrote (all sizes share one tick). `edit`: the row comes from his written edit (`chat:edit`). `held_out`: a ruled-out thing, no reading may excuse it.
**The producer sets `ask` at the place where words made it a stop, never by code name in review().** HOLDS = the row's `source_id` is one of `brief:form`, `brief:selected-option`, `brief:program`, the villa program's source, `review:owner`, `designer:building`, or a source the review does not know (unknown = holds). WORDS = `brief:text`, `chat:edit`, no source.
Producers that ask:
- `acs_brief_check.check`: every mismatch of a words row, «مقاس مقترح» of a words row, a clear height set by words that cannot be measured, the fleet count when it was read from a sentence. Not: a fleet count that is invalid in the model, or one read from the heading the page writes («عدد الرافعات: 3»): these hold. `check()` still returns them in its FIRST list.
- `acs_plan_review._program`: site_width_m, site_depth_m, level_count (and any other metric) of a words row that misses. `layout_unmet_issues`: only when its requirement_id is a words row.
- `acs_dwelling_zoning` / `acs_type_review`: UNASKED_* that block because of his words (ruled_out, or a storey count read from words).
- `acs_site_features`, by exact call: BOUNDARY_PARTIAL_FULL, BOUNDARY_UNWANTED, BOUNDARY_MISSING, BOUNDARY_MISMATCH, GATES_CAR, GATES_PEDESTRIAN, STALL_COUNT (its blocking form), when they were read from a sentence. A number read from the heading the page writes («بوابات السيارات: 2», `_GATE_ANSWER`) holds. BOUNDARY_ROOM, BOUNDARY_HEIGHT, BOUNDARY_NO_GATE, BOUNDARY_TOO_SMALL, GATE_*, STALL_ROOM/OUTSIDE/OVERLAP, PLOT_SIZE_MISSING always hold.
- `warehouse_planning`: WAREHOUSE_DOCKS_FEWER_THAN_STATED when the number is from words. Trucks outside the plot, court, loading doors, exits: hold.
- `acs_villa_program`: VILLA_MAJLIS_FAR, VILLA_KITCHEN_INTERIOR when words made them stops; VILLA_GUEST_WC_MISSING only when `program is None`.
- `acs_plot_rules`: PLOT_ZONING_* and the landing rule when only words asked for it. `resolve` stamps where the landing came from (box or words); a stamp that does not say = holds.
**A ruled-out storey that is only asked never switches another check off**: `_ruling_out` / `ruled_out_here` get only HELD ruled-out storeys, so an annex or basement with no stair still has its stair finding. It drops only its own twin (UNASKED_*).
**Said once**: the review's own guards (ruled_blocked, `said`, «said once») run as today on the whole list. Twins (parking row and SITE_STALL_COUNT, docks row and WAREHOUSE_DOCKS_FEWER_THAN_STATED, storey row and UNASKED_*, …) end as one line; the one that holds wins, else the one with his words.
The `message` of an existing finding and the format of `judged_key` DO NOT change (stored judgements match on them).

## A2. Approval
- `review()["can_approve"]` = no issue without `ask`, and the scopes as today, where an asked finding does not make a scope FAIL. A held finding of the same scope does.
- `review()` gives every asked issue `ask["key"]`: first 16 hex of sha256 over (the version's content hash, code, requirement_id, room_ref, message). Same version, same line = same key; another version = another key. Keys are unique within a version.
- `approve(..., acknowledge_unmet=())` through PlanWorkspace.approve, PlanLockWorkspace.approve and acs_plan_commands ("approve" command field `acknowledge_unmet`, a list of at most 128 strings). Not already approved, and some asked key not given → PlanError `UNMET_ACKNOWLEDGEMENT_REQUIRED`, with exactly:
  «لم يُعتمد المخطط بعد: فيه فروق عن وصفك لم تضع علامة أمامها. حدّث الصفحة، ثم اقرأها في «اعتماد المخطط» وضع علامة أمامها.» A held stop still gives PLAN_NOT_READY first. A version already approved is approved again without keys, as today. Unknown keys are ignored.
- The receipt keeps what he accepted: `accepted`: [{"key","said","understood","drawn"}], optional (old receipts lack it; `_validate_approval_shape` accepts absent or a well-formed list ≤128 with bounded strings), through BoundApproval, result["approval"], `_approval_from_result`, approval_document, and back on load. The database keeps the receipt's JSON as given: no migration. Hashes and history do not change.
- Users of `can_approve` that mean "nothing at all is wrong" (acs_design_library.py:425) use: no issues.

## A3. What the page gets (service `view`)
`review_findings` as today (asked ones included, severity "error", with all their flags and `asked: true`), plus a new top-level list **`differences`** (only for the head draft that is not approved; [] when none), complete and sorted, never cut below what the approval needs:
```
{"key","code","requirement_id","room_ref","said","understood","drawn","group":"own"|"sizes"|"common","tick":str|None,"why":str|None,"judged":"right"|"misread"|None,"edit":bool,"accept_design_value":bool,"room_size":str|None,"change":str|None}
```
- `group`: "sizes" when ask.size; else "own" when ask.own or judged "right"; else "common". `tick` (own only) says the thing itself: «أقبل 4 بدل 5», «وجود المسبح يناسبني», «أقبل التصميم بلا غرفة سائق».
- `why`: with judged "right": «قرأها الذكاء الاصطناعي كما قرأناها، فالأرجح أنها طلبك.»; with "misread": «قرأ الذكاء الاصطناعي وصفك كاملًا، ويرى أن المقصود غير ذلك: …».
- Order: his written edit, judged right, storeys, ruled out, flats and rooms, missing things, sizes, land, the rest, judged misread last.
For an approved version: `accepted_differences` = the receipt's `accepted` list (or absent).

## A4. The judge, the correction, the job
- The judge is shown every finding that carries `ask` (not only words rows of today's metrics). Its reply's `reading` may be "right", "misread" or "unsure"; rule 5's last sentence becomes «إن شككت فاكتب "unsure".» The judgement is stored with `"v": 2` and also `"right": [{"key","said"}]`. A stored v1 judgement has no "right": read it as unsure.
- "misread" makes a finding TOLD (a note, as today) only for today's `_READ_METRICS` and the fleet. For everything else (sizes, areas, land, storeys, limits, ruled-out things, site, villa, plot findings) the line stays ASKED with the judge's reason beside it (`judged:"misread"`).
- `correctable`: an asked finding is sent to the paid correction only when judged "right". Held findings as today.
- `_judged` keeps a judgement when the findings that HOLD are no worse; a twin that appears of a line judged misread is the same line, not a reason to throw the judgement away.
- `blocking_list` marks an asked line `"decision": true, "asked": true`. A quick design whose stops are all decisions is saved as done, as today. In a mixed job card the page lists asked lines apart: keep `asked` through `blocking_of` (acs_workspace_http.py).
- The designer's sandbox README and the prompt lines that order "zero blocking findings": a finding that carries `ask` rests on a sentence of the brief: read the sentence again; change the design only if it is his request; otherwise say so in checks.json; it does not count as blocking.

## A5. What he typed holds
- Page, `buildStatedProgram`: a typed width, depth or number of storeys ALWAYS gives a `brief:form` row with its own written line as evidence, also when the words say the same, something else, or an extra storey. The doubts said today stay. The server keeps the typed row (it wins over a row read from the words for the same metric).
- A typed storey count is met by the count itself, or by the count plus the extra storeys his words name (basement, mezzanine, annex), exactly as the words row accepts today.
- The other boxes of a full design (core/typed-lines.mjs) travel as sentences at the end of the brief: the page also sends them as **`typed_lines`**: a list of strings (≤ 60, each ≤ 300 characters), each a whole line of the brief that is sent. The server (design_command) checks that; keeps them in the command; and at admission a row read from inside such a line gets `source_id: "brief:form"` (requirements_for). The free list before a start (design_rows) takes the same field.
- A box the page filled from the text and he did not touch is not `typed_lines` work for this release: leave as is.

## A6. The page
A new module `public/app/ui/approval-differences.mjs` draws the box **inside the approval card, above the approval ticks** (step 3; member-studio-panel moves that card into the studio), only for the head draft and only when `differences` is not empty. Everything is plain text nodes. Phone first (360 px).
- Title: «فرق واحد بين وصفك والتصميم» / «فرقان بين وصفك والتصميم» / «3 فروق بين وصفك والتصميم» (3-10 فروق, 11+ فرقًا).
- Lead: «قرأنا وصفك آليًا وقارنّاه بالتصميم. قد نكون فهمنا بعض كلامك خطأ، وقد يفوتنا فرق ليس هنا، فراجع المخطط بنفسك.»
- Line: «كتبتَ: «خمس غرف نوم». فهمنا: 5 غرف نوم. في التصميم: 4.» Without `said`: «فهمنا من وصفك أنك تريد: سور حول الأرض. في التصميم: لا سور.» From an edit: «طلبتَ في تعديلك: 5 غرف نوم. في التصميم: 4.» On an uploaded plan «في مخططك» instead of «في التصميم». `why` under it in the muted style.
- Beside each line, visible (not folded): «اطلب إصلاحها بالكتابة» (as today's button), «غيّر طلبي إلى ما في التصميم» where accept_design_value, and on a size line first the free «أنشئ نسخة بالمقاسات الصافية المطلوبة».
- Ticks: own lines have their own tick (`tick`); all sizes together one tick «هذه المقاسات تناسبني.»; the common ones together one tick «قرأت ما سبق، والتصميم كما هو يناسبني.» One line in all = one tick.
- The approval button stays off until the ticks are pressed, and while one is missing the card says: «بقي قبل الاعتماد أن تقرأ الفروق وتضع علامة أمامها. وما لا يناسبك منها اطلب إصلاحه بالكتابة.» The ticks are cleared when the version changes, not on every redraw. `approve` sends `acknowledge_unmet` = the keys of the ticked lines. On UNMET_ACKNOWLEDGEMENT_REQUIRED the page fetches the state itself and scrolls to the box.
- The notes list («ملاحظات») leaves out findings with `asked:true` (they are in the box), and with nothing else it says «لا ملاحظات تحتاج إصلاحًا. وفي «اعتماد المخطط» 3 فروق عن وصفك تنتظر نظرتك.» instead of «لا ملاحظات…». `differences` and `accepted_differences` join VIEW_KEYS.
- After a save by the quick generator or the designer with differences, the status says «حُفظ المخطط نسخةً جديدة. فيه 3 فروق عن وصفك كما قرأناه: اقرأها في «اعتماد المخطط»، ثم اعتمده كما هو أو اطلب إصلاحها.» After a free edit that adds one: «حُفظت نسخة جديدة، وفيها فرق جديد عن وصفك: …». Never «تمنع الاعتماد» for an asked line.
- The needs-repair card: asked lines leave the first list and its total and stand under «وهذه فروق عن وصفك كما قرأناه. لا تمنع الاعتماد، وتقرؤها قبله:».
- On an approved version with `accepted_differences`: one quiet folded line «اعتمدتَ هذه النسخة وفيها 3 فروق عن وصفك» with the lines.
- ui/design-start.mjs: HELD_LEAD = «سنقارن التصميم بما قرأناه في وصفك، ونعرض عليك كل فرق قبل الاعتماد:»; HELD_BOXES = «سنراجع التصميم على ما كتبته في الخانات، ونعرض عليك كل فرق قبل الاعتماد:».
An old open page with the new server shows the line among its notes and gets the Arabic refusal above; a new page with the old server sees no `differences` and works as today.

## Not in this release (named so nobody adds it)
Release B: refusals before the start, confirmations, `fit_refusal` as a doubt on the quick path, `_from_brief` marks, follow_chat_request. Files that print what he accepted (the receipt keeps it from now on). Keeping an acceptance across versions. «لم أقصد هذا». Ruled-out things the patterns miss.

## Proof
Python, page and browser suites; harness/harm.py: of 321 right buildings, those that cannot be approved at all = only fair ones; the number with a difference to read is reported with its ticks; harness/mirror.py: every break stopped today is held or asked, none silent; the silent number is reported beside it. review_compare on the synthetic buildings: no new stop; every finding that left "stops approval" is found among the asked. Planted misreadings on every path stop nothing; typed twins still stop. Suites the critics found to assert today's rule: test_brief_requirements, test_dock_count_by_use, test_entrance_side, test_named_refusals, test_negation_requirements, test_plain_facts, test_quickgen_launch, test_room_dimensions, test_score_plan, test_setback_line, test_shape_byte_identity, test_study_corpus, test_workspace_state_packets, test_site_access_contract, test_designer_workspace, test_street_answer. A test may change only from "cannot be approved" to "asked: refused without its key, approved with it". Any other change of a test is a regression to be repaired in the code.
