# Map: the signed-in page, where a pattern's reading of the description has power

Code: /home/user/wt/r1 at e8f84143, read only. Paths below are under `public/app/` unless they start with `acs_`.
Proof scripts (all invented texts): /home/user/wt/fx-out/r1/maps/proofs/ `p1 … p12` and `fake.mjs` (the other files there are not mine).
Run Node ones: `cd /home/user/wt/r1 && TMPDIR=/home/user/wt/tmp node <file> < /dev/null`. `p2.mjs` writes /home/user/wt/tmp/map_bodies.json, which `p2.py` and `p3.py` read.

## 0. Five things step 1 must know

1. **The mark that says "typed" is unreliable on the page, both ways.**
   - Typed, but sent as read: he types 3 floors and the words say «3 أدوار» → one row, `source_id: brief:text` (`core/brief-program.mjs:3167`). If `brief:text` rows become advice, a number he typed becomes advice (p1 S1).
   - Read, but sent as typed: «استخدام كل القيم», «اقرأ الأرقام من وصفي», a version opened on another device, a followed land box (p7 E1, E2, E4; p8 R1).
2. **A typed value that contradicts a misreading loses its row, and the misreading becomes the requirement.** Typed 2 floors, «بيت جارنا 3 أدوار» → no row is sent; the line «عدد الأدوار: 2» is glued to the text; the server reads 3 and holds the design to 3. A plan with exactly his 2 floors is blocked: «طلبتَ 3، وفي التصميم 2» (p1 S2, p2, p3).
3. **In a full design only land and floors travel as rows.** Every other box (table, villa, flats, building size, land block) travels as a sentence glued to the description (`core/typed-lines.mjs`, `ui/design-start.mjs:112 sentBrief`), which the server reads by pattern and marks `brief:text`: the table's «6 غرف نوم» comes back `stated_room_count 6 brief:text`, "judge may excuse" (p2 S4, S5). **If step 1 only turns `brief:text` into advice, every count he typed in the table stops binding.** The server refuses other rows: `stated_requirements` takes only site_width_m, site_depth_m, level_count, at most 3 (`acs_designer_workspace.py:909-915`, p10).
4. **The judge can never excuse land or floors, and never runs for a quick run.** `word_findings` (`acs_workspace_service.py:1865`) hands over only rows of `BRIEF.rows_for`; `judged_key` covers nine metrics. `level_count` and `stated_plot_m` are not among them (p2, p3, p10). `stated_plot_m` also has no accept press: with it the version cannot be approved.
5. **A row that is only removed comes back.** Removed from the version, `current_rows` leaves it out, but `requirements_for` (the next design from the same text) reads it again (p10). «لم أقصد هذا» needs a kept record, not a deletion.

## 1. What the page sends, and how the server can tell

| Where it travels | Mark | Can the server tell? |
|---|---|---|
| `requirements` row, words gave it (or he typed the same) | `brief:text` | says "read" even when he also typed it |
| `requirements` row, typed and words silent | `brief:form` | says "typed" even when «استخدام …» or a version put it in the box |
| chosen option, program card, villa program | `brief:selected-option`, `brief:program`, `VILLA_SOURCE`, with `source: inferred` | yes, but the villa and flat boxes behind them may have been filled by a pattern |
| glued sentence in `brief` | none; becomes `brief:text` on the server | no |
| `plot` (quick run) | none; `acs_plot_rules` stamps `user` | no: what `_from_brief` fills from the words is stamped `user` too (p5) |
| `building_type` | only when a chip or an answer was pressed | yes; otherwise the server reads the type itself |
| `as_written` | the doubts he was shown, word for word | yes |

Every page row carries `confirmed: true` and `source: requested` (except the inferred ones). The server looks at `source_id` only in `judged_key`, `held_to_its_words` and `current_rows`, never when it decides whether to stop a start.

A useful fact for step 1: sent a `brief:form` row of 2 floors with its glued line, the server keeps 2, adds no second row and raises no doubt (p11). For land it keeps the typed row too, but refuses the start (`BRIEF_FIELDS_CONFLICT`) unless `as_written` is there. So point 2 is repaired in `buildStatedProgram` alone for floors, and in both places for land.

## 2. The places, full design

| # | Where | What a pattern does | What he sees and how he gets out | Proof |
|---|---|---|---|---|
| F1 | `core/brief-program.mjs:3158-3165` buildStatedProgram | contradiction → his typed row dropped, line glued | a doubt in the confirmation; «أعدّل وصفي» or «ابدأ ودع الذكاء يفهم وصفي». Starting = held to the misreading | p1 S2, p2, p3 |
| F2 | `:3174-3176` (plotConflict 2869) | a plot in the words that is not his → both typed land rows dropped | the same doubt; afterwards the review blocks on `stated_plot_m` with no button | p1 S3, p3 |
| F3 | `:3167` | typed = read → marked read | nothing | p1 S1 |
| F4 | `ui/brief-review.mjs:520-535` stated, boxes folded | his typed floors are replaced by the reading (`typed[key]=''`) | one clause: «أخذنا بوصفك لا بالخانة في عدد الأدوار» | p7 E3 |
| F5 | `core/typed-lines.mjs` against/box, folded or uploaded plan | table row dropped in favour of the reading | the same clause | p4 T |
| F6 | `ui/connected-workspace.mjs:1713` typePick.ask, `ui/building-type.mjs:149` typeToAsk | "not sure" stops the start | a question with two or three buttons; one press answers it | p8 T2 |
| F7 | `ui/building-type.mjs:244-248` | his pressed chip is set aside by a type word | a note under the chips; pressing the chip again wins. `building_type` is then not sent | p8 T1, p9 |
| F8 | `ui/design-start.mjs:58-82` designHeld, HELD_LEAD line 14 | every reading is told as what the design will be held to | a list, no control on a line | p4 H |
| F9 | `ui/design-start.mjs:88` landClashes → typed-lines | a street, setback or width read in the words → a doubt; the box's sentence still goes | «أعدّل وصفي» or start | read |

## 3. The places, quick generator

| # | Where | What a pattern does | Way out | Proof |
|---|---|---|---|---|
| Q1 | `core/brief-program.mjs:2971` | a count that is not a request must be put in the table | only: rewrite the text | p4 Q3 |
| Q2 | `:2972`, `:2976`, `:2938`, `:2940`, `:2960`, `:2968` | contradiction of floors, land, cap, annex, two values, flats a floor: throws | only: rewrite the text, or change the box to the wrong number | p4 Q1, Q2, Q3b |
| Q3 | `ui/connected-workspace.mjs:1637` preflight, `core/plot-rules.mjs:373-430` | setbacks and streets read from the words fill what is empty, then refuse | type setbacks in the four boxes, or rewrite. The message names only the boxes | p6 |
| Q4 | `ui/connected-workspace.mjs:1806-1816`, called at 2793 | the parking codes of the same check stop «التالي» | parking boxes | read |
| Q5 | `ui/connected-workspace.mjs:1676` quickNotDone → `designHeld` with no doubts list; `ui/design-start.mjs:76` rethrows `BRIEF_*` | a server doubt stops the run, although the page has a "start anyway" for box clashes | rewrite | p4 H2 |
| Q6 | `ui/brief-decisions.mjs:518-529` check({quick}) | conflict, open required question or a warning throws | the panel's own answers, or rewrite | read. Three tries at a false stop gave none (p12) |
| Q7 | `ui/plot-rules.mjs:110-130,299` resolve/command | «تلقائي» goes out as front_setback or pilotis, chosen with the pattern's villa, basement and streets | choose the place himself | read |
| Q8 | `ui/residential-options.mjs:35-40` villa() | the words switch the villa boxes for the flat boxes; typed ones of the other kind are not sent | said in the confirmation (typedNote `unused`) | read |
| Q9 | server: `generation_command` 1182-1262 | plot_conflict, extra_level_conflict, fit_refusal, villa bathrooms: refused with no `as_written` | rewrite | read |

## 4. The places, boxes filled or overwritten

| # | Where | What happens | Proof |
|---|---|---|---|
| B1 | `ui/brief-review.mjs:438-454` apply, 470 «استخدام كل القيم» | one press overwrites typed floors 2 with the neighbour's 3 and adds the parents' 7 bedrooms to the table. Not linked: when he corrects the text the values stay and go out as `brief:form` and «المجموع 7 غرف نوم.» | p7 E1 |
| B2 | `ui/residential-options.mjs:78-79` on «اقرأ الأرقام من وصفي» | reading alone (no «استخدام») overwrites typed villa bedrooms 4→7 and maid no→yes, with no message; street, city and parking keep typed values | p8 R1 |
| B3 | `ui/brief-review.mjs:541-566` fill (line 562) | a version opened with no local draft: `brief:text` land and floors are linked boxes (follow the text), but `brief:text` table rows are added as his own; he deletes the sentence and 7 bedrooms are still sent | p7 E2 |
| B4 | `ui/brief-review.mjs:267-291` followWords, syncStarterFields | linked boxes are rewritten at every key. Right for examples; the box is linked until he types in it | p7 E4 |
| B5 | `ui/brief-review.mjs:520` with a linked land box | «أرض 20 × 25 م» from a version goes out as two `brief:form` rows although nobody typed them | p7 E4 |
| B6 | `ui/brief-reader.mjs:497-510` versionFields, 541 | flats, rooms per flat, city, villa boxes come back from the version whatever their mark | read |
| B7 | `acs_plot_rules._from_brief` + `acs_brief_reader.plot_input` 1035 → `ui/brief-reader.mjs:481` plotFields | setbacks and the street width read in the words are stamped `user` and fill the boxes on the next device | p5 (server half); the page half read |
| B8 | `ui/brief-review.mjs:308` onScope | an answer in the panel fills cwUnits. His own press: not a harm | read |

## 5. Shown as his own statement

- `ui/design-start.mjs:14` HELD_LEAD (F8). After step 1 the sentence is untrue for pattern rows: split typed from read, and say of the read ones that they do not stop approval.
- `ui/brief-review.mjs:455-480`: every card reads «مذكور في الوصف», also for «7 غرف نوم» of another house.
- `ui/brief-review.mjs:402-436`: «إدخال منك» for a box that B1–B3 filled.
- `ui/brief-decisions.mjs` panel «هذا اللي فهمناه من وصفك»: both «3 أدوار» and «دورين» listed as facts (p4 F).
- `ui/connected-workspace.mjs:1167, 1197` requirementsText / requirementSource (step 3): the row's evidence is quoted as « — من: «3 أدوار»». `source_id` is not used, so a reading and a typed value look alike.
- `acs_workspace_service.mismatch_message`: «طلبتَ 3».
- `ui/building-type.mjs:276` line(): «نوع المبنى: مدرسة، كما في وصفك.» (p9).

## 6. Buttons beside a note today (`ui/connected-workspace.mjs`)

All are put in `more`, the «التفاصيل» fold of the note (1021). The fold is closed by default.

| Button | Line | Condition | Command |
|---|---|---|---|
| «غيّر طلبي إلى ما في التصميم», «أوافق على المقاس المقترح», «أوافق على المقاس المنفّذ» | 1024-1028 | REQUIREMENT_MISMATCH, `accept_design_value`, row found | `accept_design_value` {expected_head, requirement_id, confirmed} (1084-1089) |
| «أنشئ نسخة بالمقاسات الصافية المطلوبة» | 1029 | `room_size`, first note only | `clear_sizes_version` |
| CLOSE_VOIDS_LABEL | 1034 | PLAN_INTERIOR_VOID, first only | `close_voids` |
| OWN_BATH_LABEL | 1040 | ensuite_bedroom_count, first only | `ensuite_version` |
| STAIR_DOOR_LABEL | 1047 | STAIR_DOOR_ON_FLIGHT | `stair_door_version` |
| «أقبل غرفة بلا نافذة», «أقبل غرفة ضيقة» | 1054-1057 | `accept_room` | `accept_room_finding` {room_ref, code, confirmed} (1123) |
| the answer's own label, and its «لا» | 1060 | `issue.answer` | `street_answer` |
| «اطلب إصلاحها بالكتابة» | 1063 | every note except the automatic roof | none; writes into #cwChat |
| «أوافق على هذا التصحيح» | `ui/repair-record.mjs:41` | `can_accept` | `accept_repair` {repair_id} (1093) |
| the ticks of the approval box | 2850-2851 | | `approve` with `acknowledge_*` |

The label «أقبل ما في التصميم» of table 4.5 is not on the page; the present one is «غيّر طلبي إلى ما في التصميم». «طلبك بندًا بندًا» (`ui/repair-record.mjs:83` fillRequest), the judge's list, has no button.

## 7. Where the two presses go, and what each needs

Place: in the findings loop directly after 1028, for a note whose finding carries a new flag (say `issue.reading`, true when the row's `source_id` is `brief:text`).
- «لم أقصد هذا»: on every such note, blocking (judge said "right") or advisory.
- «هذا ما أردته»: on the advisory ones.
- Not inside the closed fold alone: on a blocking note of this kind the press is his only free way out where `designed_value` is None (land pair, land area, parking, pool, ceiling height, shape, capacity).

From the server:
1. `requirement_id` on advisory notes. Today it is `None` for all of them (`acs_workspace_service.py`, the `advisories` list, 595-598), so no press can name its row and the page cannot find the row either (`requirementOf`, 1006).
2. The flag on the finding, for all metrics, also land, floors and the quick run's rows (`room_count`, `unit_count`, `dock_count`), which have the mark but no path to the judge.
3. Two commands, e.g. `requirement_not_meant` and `requirement_meant` {expected_head, requirement_id, confirmed}: same design, new version, as `accept_design_value` 725-763. Add them to `acs_workspace_http.py:2547`, `acs_plan_commands.py:28`, the page's SAVE_ACTIONS (635).
4. «هذا ما أردته»: the row keeps its value and gets `source_id: review:owner` (`judged_key` then returns None and `current_rows` keeps it: p10). `_owner_decision` cannot be used as it stands: it writes «قرار المالك … (بدل X)» and takes the design's value.
5. «لم أقصد هذا»: a kept record, not a deletion (point 0.5). Every reader of the words must honour it: `current_rows`, `requirements_for`, `extract`/`with_absent`, the `_program` of `acs_plan_review`, `plot_conflict`, the setbacks of `acs_designer_workspace` and `_from_brief`. And the page: with the old sentence still in the box, F1, Q1 and Q2 stop or replace again at the next start unless the record comes back with the version.
6. Two rows from one misreading (site_width_m and site_depth_m) should fall with one press.

Words for the press, the confirm and the status line: put them and the drawing in `ui/repair-record.mjs` (it already draws a row with a button and a confirm for `accept_repair`); connected-workspace gets one import, one call and one command function.

## 8. The changes on the page, smallest set

1. `core/brief-program.mjs` buildStatedProgram: a typed value always gives a `brief:form` row with its glued line, also when the words agree or contradict; a value only read gives no row. The doubt stays a doubt. (Do not reuse the words' span as evidence for a typed row.) Same for `buildBriefProgram` 3014-3030 and its throws at 2938, 2940, 2960, 2968, 2971, 2972, 2976.
2. A way for the table, villa, flat and building boxes to bind in a full design: rows, or a typed field the server turns into `brief:form` rows. Without it point 0.3 happens.
3. `ui/brief-review.mjs`: apply and fill keep where a value came from (the box linked; the table row with its `source_id`); stated() stops blanking a typed box; the same for `ui/residential-options.mjs:78-79`.
4. `ui/design-start.mjs`: HELD_LEAD in two lists; the `BRIEF_*` rethrow goes with the server's refusals.
5. `ui/building-type.mjs:244`: a pressed chip stays, and the note asks instead.

## 9. Size budget (307,200 bytes a module; `tools/check_index_guard.py:39`, passed at e8f84143)

| File | bytes | left |
|---|---|---|
| ui/connected-workspace.mjs | 293,875 | 13,325 |
| ui/workspace-ui-wiring.js | 302,674 | 4,526 |
| core/brief-program.mjs | 256,438 | 50,762 |
| ui/brief-review.mjs | 50,252 | 256,948 |
| ui/design-start.mjs | 10,914 | 296,286 |
| core/typed-lines.mjs | 14,830 | 292,370 |
| ui/repair-record.mjs | 7,542 | 299,658 |
| ui/residential-options.mjs | 32,182 | 275,018 |
| ui/building-type.mjs | 23,054 | 284,146 |
| ui/plot-rules.mjs | 24,782 | 282,418 |
| ui/brief-reader.mjs | 43,174 | 264,026 |
| ui/brief-decisions.mjs | 26,580 | 280,620 |
| core/plot-rules.mjs | 46,257 | 260,943 |
| core/brief-decisions.mjs | 37,546 | 269,654 |

The design's "connected-workspace.mjs is 1,717 bytes below its limit" is out of date. After any change: `python3 tools/bundle_report.py && python3 tools/check_doc_claims.py --fix`.

## 10. Not checked

- No browser: the page was a small fake DOM, and `connected-workspace.mjs` itself was not run (its body for a full design was composed from its own modules, p2). Lines 1700-1740 and the review loop are read, not run.
- F9, Q4, Q6 (no false stop found in three tries), Q7, Q8, Q9, B6, B8 and the page half of B7 are read, not run.
- p3's plans are hand-made two-room models used only to measure floors and land; the whole review was not run on them.
- Which share of real descriptions meets each case is not known.
