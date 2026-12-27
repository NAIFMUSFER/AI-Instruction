# The mirror of step 1: which real misses stop stopping, and the smallest rule

Worktree `/home/user/wt/r1` at `e8f84143`, read only, nothing changed. Examples: `maps/mirror_examples/ex1.py` … `ex7.py` (every text invented; the
plans are the builders of `tests/remediation/review_plans.py` and `facts_buildings.py`, imported). Run each with the command of RULES.md, with
`PYTHONPATH=.:tests/remediation:/home/user/wt/fx-out/r1/maps/mirror_examples`.

"Silent" below means: `acs_brief_check.check` patched to hand all its findings over as notes. It is step 1 without anything in its place.

## 1. The answer

1. With patterns silent, all 16 kinds `acs_brief_check` can measure as missed (15 metrics and the forklift count) went from "stops" to approvable with only a note
   (ex1, ex2, ex3 h, ex7). For a finished design nothing else stops them, except the few cells named in table 2.
2. The note is not a safeguard: brief notes are the last of the advisories (dome: number 9 of 9 in ex4 m), the page shows the first 128, each led by
   «ملاحظة استشارية لا تمنع الاعتماد».
3. The judge is no net either. It is called on one path only, it is asked only about what already blocks, and its own "unmet" never stops approval (ex3 c).
4. The smallest rule that keeps both promises has two answers, not three:
   **what he typed, tabled, wrote in an edit or decided HOLDS; every other measured miss is ASKED ONCE, in one list, before approval.**
   A machine's reading, pattern or AI, never holds. The judge's "misread" removes a line from the list; "right" and "unsure" leave it there.

## 2. Metric × path

T = still stopped by a typed or tabled value. P = by the plot form's own rules. "none" = nothing left. Paths: **D** AI designer, **Q** quick generator, **U** uploaded plan
read as drawn, **E** written edit (keeps the rows of the version it edits; also binds what the edit itself says, `chat:edit`), **M** managed route (rows as D, never a judge).

| metric | stops today on | judge can excuse / one press today | with patterns silent, what still stops it |
|---|---|---|---|
| stated_plot_m | D Q E M | no / **no** (dead end) | T: `site_width_m`, `site_depth_m` (D Q M E). Else none |
| stated_plot_area_m2 | D Q E M | no / **no** (dead end) | none (no typed area; two typed sides give it indirectly) |
| stated_room_size_m | D Q E M | no / yes | T only for a size typed in the quick table. «مقاس مقترح» passes unasked (ex4 k): breaks "ask him before reducing" |
| stated_room_count | D Q E M | yes / yes | T: quick table (`room_count`, `ensuite_bedroom_count`, by-storey rows). D and M send none: none |
| stated_room_area_m2 | D Q E M when a room of that name is found; else a note today too | no / yes | T: `min_space_area_by_role_m2` (Q) |
| stated_setback_m | D Q E M; a note when the land or the street side is unknown | no / yes | P when he typed setbacks (`PLOT_OUTSIDE_ENVELOPE`, ex5 g). On Q his words are copied into the plot rules by a pattern and still stop (ex6 r) |
| stated_parking_count | D Q E M | yes / **no** (dead end if the judge does not excuse it) | P when typed, but it measures what the strip could hold, not drawn stalls (typed 3, none drawn: approvable, ex5 g) |
| stated_pool_size_m | D Q E M | no / **no** (dead end) | none |
| stated_dock_count | D Q E M | yes / yes | T `dock_count` (Q). A row of the same kind switches off `warehouse_planning._dock_findings` (`rows`, :3536), so D is silent while U still stops (ex3 h). No door at all stops everywhere |
| stated_clear_height_m | D Q E M | no / **no** (dead end) | none |
| stated_units_per_level | D Q E M | yes / yes | T: `unit_count_per_level`, `unit_count`, confirmed floor program (Q) |
| stated_space_present | D Q E M | yes / yes | villa rules for a missing kitchen or bathroom only; else none (majlis, driver, pool, lift) |
| stated_entrance_side | D Q E M | yes / yes | none for a villa: a typed street on the other side is approvable and not told (ex5 g); for flats advisory only |
| **stated_space_absent** | **all five** | no / yes | basement, annex, mezzanine: `UNASKED_*` with `ruled_out` still stops, read by the same pattern (ex2, ex3 h). **Pool, lift, majlis …: none, approvable on every path** (ex2, ex3 i). Breaks the decision on «بدون مسبح» |
| stated_level_max | all five | no / yes | T: `level_count`. Else none: «بدون دور ثاني» on three storeys is approvable and not even told by the type rules (ex7); a counted «دورين» is only told (`UNASKED_STOREY`) |
| level_count read by a pattern (D M: `brief-level-count`) | D M | no / yes | **still stops**: measured by `acs_plan_review._program`, not by `check` (ex1, ex2). A misreading here survives step 1 |
| forklifts (`brief-forklift-count`), also when the text holds two different counts | D Q U E M | yes / **no** | none |
| shape, unsupported, capacity, other area | nowhere | – | a note today and after |
| boundary wall wanted, refused or its height (`acs_site_features.access_findings` :1111) | D Q E M | no / no | **still stops**, its own pattern (ex3 h) |

U carries only ruled-out things, the storey cap, shapes and undrawn elements (`acs_workspace_service.stated_rows` :1103, :1106). A text «خمس غرف نوم» beside an uploaded plan with two is
approvable today without a word (ex1). Step 1 changes nothing there, but the rule "same checks for every path" is not kept today.

**Life safety and plan validation** stop none of these: they measure geometry, exits, stairs, falls and access. They are the same before and after.

### Paths and the judge

| path | who reads again | what happens to a real miss with patterns silent |
|---|---|---|
| AI designer, text service | `acs_openai_design._run` → `_admit_generated` (:2587) | the judge gets an **empty** list (`word_findings(revision, blocking)`, ex3 d); only its own demands may name the miss, and they do not stop |
| same, judge failed, out of time or money, cut reply, no demand quoting him | `JUDGE.result` → None (:270) | nothing kept on the version; a note |
| same, server restarted | `_finish_from` → `deliver(…, admitted=settle)` (:772) | no judge, no correction |
| quick generator | none (`generate_and_save` :2343) | a note |
| uploaded plan | none | a note, or nothing at all |
| written edit | none; the old judgement stays and the page calls it stale | a note. Today a changed number makes an excused finding stand again (ex4 j); with a silent rule it would not |
| managed route and «احفظ التصميم كنسخة» | none (`acs_designer_workspace.advance` :2051, re-import :3139) | a note |

## 3. What rests on "it blocks" and falls silent with it

- `judge_gate` (:1891) asks only about blocking findings. Feed it the asked lines.
- `_judged` (:1905): a judgement that raises a stop is refused, `JUDGEMENT_CHANGES_REVIEW` (ex3 d), and the design is then saved **with no judgement**. So "right makes it stop" (DESIGN 4.5, last row)
  does not work without changing `_no_worse`. The rule of section 4 does not need it.
- `accept_design_value` (:752) answers `REQUIREMENT_ALREADY_MET` when the finding is a note (ex5 l): his press disappears exactly when it is needed.
- `SH._held_reasons` (`acs_self_heal.py:446`): a free repair that turns a bedroom he asked for into a store is held today, and is applied with patterns silent (ex3 e). `correction_gate` (:2212)
  uses the same function, `_missed_rooms`, and `stated_by(left) <= stated_by(blocking)`.
- `correctable` (:1911): the paid correction is told the pattern misses only through `blocking`.
- `generate_and_save` (:2436): an unmet line must count as "waits for his decision" (`only_decisions` :1972), so the quick design is saved, not failed.

One helper answers all of it: `BRIEF.unmet(model, rows, brief)` = the asked lines. Repairs, the correction and the judge use "stops or is asked"; only `can_approve` treats the two differently.

## 4. The rule

**A measured miss is one of three:**
1. **Holds** — the row is his own: typed field, quick table, floor program, `chat:edit`, `review:owner`. Way out as today: correct the design, or «أقبل ما في التصميم».
2. **Asked once** — any other measured miss, whoever read it. The version is saved and shown as usual. `approve` is refused by the server until he pressed for exactly these lines.
3. **Told** — nothing measured («نحو»، "later", no land, room not found by that name, capacity, other area), or the judge said "misread" with his words and a reason.

**What is asked:** every metric of table 2 that yields a mismatch, including a proposed size, a clear height that cannot be measured where it is mandatory, forklifts, `level_count` read by a
pattern, `UNASKED_*` with `ruled_out`, `WAREHOUSE_DOCKS_FEWER_THAN_STATED` when the number came from the text, and the boundary wall. Also what is **known** not to be done although it is not measured: a dome
or a curved wall drawn straight (`not_done`), and the judge's demands "part", "unmet" and "recheck". The same thing said by two readers is one line (same key).
Not asked: what no reader can tell, never a guess.

**The box**, above the two approval controls that exist today, only when there is a line:

> قبل الاعتماد: هذه أشياء ذكرتها في وصفك ولا نجدها في التصميم. «نص كلامه» — في التصميم: كذا.
> [ ] رأيتها وأعتمد التصميم كما هو

Beside each line, optional: «هذا ما أردته» (the row becomes his: holds, and the design needs correcting) and «لم أقصد هذا» (the line goes and stays away in later versions).
**Only two kinds need their own press and are not covered by the tick:** a thing he ruled out («بدون مسبح») and a clear size that would be reduced: «أقبله» or «صحّح التصميم». This is the decided wording
"waits for his decision" and CLAUDE.md's "ask the user before reducing it".

**Presses**

| case | today | with the rule |
|---|---|---|
| nothing missed | tick + approve | the same, no box |
| sound design, wrong reading | stuck, or one press and one new version for each; five kinds have no press at all | one more tick |
| four real misses | 4 presses, 4 new versions, then tick + approve (ex5 o) | one more tick, no new version |
| a ruled-out pool drawn | 1 press, 1 version | 1 press |
| typed value missed | as today | as today |

How often the box appears on sound designs: 44 of 384 (11 %) by the design note's own count of today's pattern stops (not rerun by me); fewer where the judge answers "misread". The judge's "part"/"unmet" on
sound designs is unknown: count it on stored judgements before release; if "part" shows on more than about one sound design in ten, leave "part" as told.

**Against a silent note:** it breaks "never drop a stated requirement silently" in effect: nobody is made to see it, five of six paths have no second reader, and the files do not carry it. It costs 0 presses instead of
one tick in about one design in nine. For the unmeasured things a note is right.

**Server** (the page has little size left; the pattern already exists): `acs_plan_commands.py:383` `approve` already refuses without `acknowledge_transcription` and `grader_acknowledged`. Add `acknowledge_unmet`: the
list of line keys he saw. Equal to the server's list → approved; else `UNMET_ACKNOWLEDGEMENT_REQUIRED` with the lines. The key is `judged_key` without `said`, for every metric, plus the number drawn, so a line that changed after he
looked is asked again. Page: the grader row (`connected-workspace.mjs:857-871`, `:2847`) is the model; put the list in `brief-review.mjs`.

**Files:** the approval receipt has a closed shape (`acs_plan_store.py:105`) and the grader's acknowledgement is not kept in it today either. The list can be worked out again from the approved version, which never
changes, and printed as «لم يُنفَّذ من طلبك، واعتمدته كذلك» in the PDF booklet and report.md. Today only report.md of a designer job names such things (`acs_designer_workspace.annotate_report` :1836); the handed-over
package says nothing except the raw judgement inside the JSON's `meta` (ex3 c, ex4 n).

## 5. The judge

- Rule 5 (`acs_brief_judge.py:51`) ends «إن شككت فاكتب "right"». Today "right", "unsure", an unreadable note and no note all do the same: the finding keeps stopping, and "right" is not kept (ex3 b). So "unsure" can be added to
  the schema first, with no change of verdict.
- After the rule: "misread" (his words + reason) → told. "unsure" → asked. "right" → asked, and said first («قرأها الذكاء الاصطناعي كذلك»), and sent to the paid correction. A wrong "right" costs him one tick; a design where
  "right" stops would let an AI misreading stop him, against promise 1.
- `_READ_METRICS` goes: "misread" may then excuse a size, an area, a setback, the land and a storey count. Not a ruled-out thing: there "misread" leaves the line in the list (his negation needs his own press).
- "misread" should stay keyed with the drawn number (`said`), as now: after an edit the line is asked again, not lost.
- Keep the judge's prompt list = the asked lines, so quick, upload, edit and managed versions could be judged later without another change.

## 6. Versions already held

- **Approved:** untouched. The receipt stays valid, files stay available.
- **Drafts:** the review is computed on reading, so a pattern stop becomes an asked line by itself. Nothing stored is rewritten.
- **Which rows are his in old versions:** `source_id` alone cannot tell. The page keeps `brief:text` on a row its own pattern found and he confirmed in the quick table (`brief-program.mjs:3015-3028`). Ids can: rows the server read are
  `brief-…` or `read-…`, and so are the entrance, shape, element and every-day-room rows the page adds without showing them in the table; table rows are `text-…`/fresh ids, the designer's three are `stated-…`. In doubt: ask, do
  not hold. New versions: the table sends `brief:form` for every row he confirmed.
- **Old judgements (`v:1`):** "misread" keeps its effect; everything else is asked. Never read "no note" as "right".

## 7. Tests this needs

1. For each metric × D, Q, U, E, M: a real miss gives one asked line and approval without the press is refused by the server; with the press it is approved. The same value typed: refused with or without the press.
2. For each metric, a planted wrong reading on a sound plan: no stop, no refusal before the start, no repair started, one line, one press (ex6 q is the sketch: 11 of 12 planted kinds stop today and are "asked once"; the typed twin still stops).
3. The press for lines A, B does not pass a version whose list is A, B, C, nor one where the number drawn changed.
4. A free repair and a paid correction that lose a room he asked for are still refused when that row is only asked.
5. Ruled-out pool on every path: the general tick is not enough.
6. DESIGN step 1's test "the judge calls it right, still stops" becomes "still not approvable without his press".

## 8. Seen on the way, not asked

- Area rows depend on the wording: «المطبخ 30 م²» stops (ex7); «مساحة المطبخ 30 متر مربع» gives "no room of this name" (the label swallows the words before it) and «المطبخ مساحته 30 م²» is read as no room's area, on a plan whose
  kitchen is far smaller. Those real misses are only notes today (ex1, ex2, ex7).
- «بدون مطبخ», «مابي صالة» and «كل غرفة نوم بحمامها الخاص» give no row at all (ex1, ex2): a negation nobody holds. Only the judge could say it.
- `connected-workspace.mjs` tells him for judged demands that approval is not prevented (`not-done.mjs` lead). The sentence must change with the rule.

## 9. Not checked

The live site, the page in a browser, stored versions, real judge replies, the 384 texts and the 72 held buildings (rates quoted from the design note), the confirmed floor program's rows run end to end, and the managed and
recovery paths by running them (read in the code only). Whether step 1's typed-only page really keeps every table row is for the lane that edits `brief-program.mjs`.
