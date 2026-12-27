# Lane «reading»: final design

Judge's decision on `ai-first.md`, `one-grammar.md` and `journey-first.md`. Base: worktree `cf236211`. No code was written, no paid
request was made. Numbers marked (est.) are estimates. Everything else I reran or read in the code.

## 1. The decision

1. **The AI reads the description once, before the design starts,** for every signed-in customer and every building type. It returns a short
   list of facts, each with the customer's own words.
2. **Code never interprets text.** It checks that the words are his, that the number stands in them, and that nothing he said with a
   number is left out. Then it measures each fact in the finished plan.
3. **He sees one list** with his words beside each line, changes what is wrong, and starts.
4. **The list is stored with the version.** Review, designer, quick generator, edits and files use it. The text is not read again.
5. **Word patterns lose their power first (step 1),** before any new reader exists. A pattern alone can then never block, replace or drop.
6. If the AI reading fails or takes more than 45 seconds, the design starts from his text as written and nothing read by machine binds him.
7. A visitor causes no paid request. One small free reader on the page, generated from the same tables, says «لم نفهم» instead of guessing.

It is **ai-first**, released in **journey-first's order** (harm first) with its "unsure" answer and its «لم أقصد هذا» press, and with
**one-grammar's exact reader** kept for the visitor only.

## 2. Scores (5 is best; a and b count twice, because they are the owner's complaint)

| | ai-first | journey-first | one-grammar |
|---|---|---|---|
| (a) ends the class of faults | **5** a new way of saying something needs no code | 3 facts come only after a design; two pattern walkers stay | 2 still a grammar to extend; holds 149 of 480 facts on 60 realistic texts |
| (b) harm of a wrong reading | 4 list, guards, but "start" binds every line and the judge can no longer excuse one | 4 "unsure" by default, one press; but he sees nothing before it binds | 4 never decides alone |
| (c) no regression today | 3 adds a wait and a new dependency | **5** | 4 |
| (d) money and seconds | 3 about 2–8 cents and one wait | 4 4–8 cents (est.), no wait | **5** nothing |
| (e) code left | **5** | 3 | 3 |
| (f) safe steps | 4 | 4 | **5** |
| weighted total (of 40) | **33** | 30 | 29 |

## 3. What I checked

**Reran, same result:** corpus scores of all three; the guards; 44 of 384 sound plans blocked today; the exact reader's two engines equal on
11,197 texts; the cost tables.

**My own unseen test** (44 descriptions, 138 facts, written before running any reader; `judge/unseen/`):

| reader | right | wrong | what went wrong |
|---|---|---|---|
| server today | 74 (54 %) | 11 | mostly "each floor" or "each flat" held as the whole building; «جاري عنده مسبح» read as a request |
| exact reader | 90 (65 %) | 4 | «البيت الحالي 3 أدوار ونبي نهدمه» read as his request; an office wing's storeys read as the factory's |
| clause reader | 71 (51 %) | 2 | the same factory; a duplex count without its scope |

I read every row the scorer flagged and left out six that only use another name for the same fact, or are true as a total.
Tuned on its own corpus the exact reader shows 1 wrong in 1,992. On new text it is about 4 in 100. Telling the old house from the new one
needs understanding, not a better pattern. This is why no pattern reader gets authority.

**Corrections to the proposals**
- *ai-first* lets the page stop waiting at 45 s. That is not enough: the database allows one running job per project
  (`20261128180000_…sql:20`), so an unfinished reading would refuse the design. `call_llm` has only a 600 s limit
  (`acs_understand.py:1090`). The reading must use the adapter that takes its own limit (`acs_anthropic_text.respond(body, timeout)`).
- *ai-first* removes the judge's "misread". I keep it: no guard sees a wrong scope (0 of 753 caught).
- *one-grammar* says a reading costs at most 20 cents. That holds only for the default text service. If the second one is switched on, `call_llm` sends
  text there first, and today's limits allow **80 cents against a 20-cent hold**. The live setting was not checked.
- The same corpus gives 184 wrong (ai-first) and 191 (one-grammar), because each scorer counts extra rows differently. One scorer is needed.
- `connected-workspace.mjs` is 1,717 bytes below its size limit. The list goes into `design-start.mjs`.
- Findings 13 and 15 are faults of measuring, not reading. No proposal closed them; step 1 does.

## 4. Decisions

### 4.1 Who is the authority, for which fact, at which moment

| fact | before the start | in the finished plan |
|---|---|---|
| building type | his choice; else the AI, from the closed list | `acs_type_scopes` |
| land, streets, setbacks, building ratio | a field he typed; else the AI's line | code |
| storeys, basement, annex | a field he typed; else the AI's line | code |
| rooms, flats, parking, docks, with their scope (building, each floor, each flat, a named floor) | the AI's line | code |
| room sizes (clear, between finished inside faces) and areas, heights | the AI's line | code, ±0.05 m |
| asked for or ruled out («بدون قبو») | the AI's line, one per thing | code |
| style, neighbours, privacy, comparisons | the AI's line, marked "ACS cannot measure this" | the AI judge; advice only |
| what he changes later in writing | – | the edit's own reply; his later words win |

- When sources differ: his later words, then a field or line he changed, then the AI's line, then an assumption that is called an assumption.
- A field that contradicts the text is one question in the list, not a refusal.
- Answers he gives by pressing ACS's own questions are typed facts. They are sent as such and no longer glued to the description, where
  readers counted them again (finding 25).

### 4.2 The shape of a fact

    {"kind":"rooms","role":"bedroom","scope":"flat","value":3,"quote":"كل شقة فيها 3 غرف نوم","scope_quote":"كل شقة"}

The AI copies and never calculates: «أرضي + 3» comes back as ground 1 and above 3, and code adds. The quote is stored as the row's `evidence` with its
place in the text; notes and files quote it. Rows get `source_id: "brief:read"`; that is also the mark which stops every pattern for that version. A
reading with no facts leaves one `stated_none` row with the same mark. No database change.

### 4.3 The guards (code, free)

| guard | caught in my rerun |
|---|---|
| G1 the quote stands in his text | 2,154 of 2,154 invented quotes |
| G2 the number stands in the quote | 1,659 of 1,717 changed numbers |
| G3 every number of his is in a line or is named to him | 1,677 of 1,683 left out; 5 false alarms in 314 texts |
| G4 every negation is in a line or is named to him | 129 of 201 |
| G5 a whole-building count beside «كل» or «الواحد» becomes a question | not caught by G1–G4 (0 of 753) |
| G6 a quote may not cross a list line | from journey-first |

A line that fails becomes a question in his words. It is never changed or deleted. The guards use closed tables only: numbers, units, negations, scope marks.

### 4.4 What he confirms

One list in the dialog that exists today: «فهمنا من وصفك», each line with his words and «غيّر». Under it: «ذكرتَ … ولم نضعه في بند», the things
no line holds; they still reach the designer in his text. At most three questions, the ones that change the building most. He may start without
answering. A clear size that cannot fit is shown with the proposed size, and is reduced only with his yes.

### 4.5 What may stop approval

| the line | when code measures that the plan missed it | his way out |
|---|---|---|
| typed or changed by him, or from a later edit | stops | correct the design, or «أقبل ما في التصميم» |
| read by the AI, passed the guards, shown before he started | stops, unless the judge answers "misread" or "unsure" | the same, and «لم أقصد هذا» |
| a question left open, a failed guard, a line he was not shown | advice | «هذا ما أردته» makes it binding |
| read by a pattern (before step 3, and versions held today) | advice, unless the judge answers "right" | «هذا ما أردته», «لم أقصد هذا» |

The same table holds on every path (designer, quick generator, uploaded plan, edit). Safety and use checks are not part of it. The designer gets his full text
and the list, and is told that the text wins where they differ.

### 4.6 What patterns may still do

On the server: the guards. On the page: the visitor's reader, and filling a member's empty fields as a suggestion when the AI reading is not available. A CI
test lists the functions that take the description and use `re`; the list may only shrink.

### 4.7 One reader for page and server

- **Signed in:** the page reads nothing. It asks the server when he presses «صمّم», or opens the table of the quick generator. Not while he types.
- **Visitor:** `core/facts-reader.mjs`, the exact reader, over tables generated from `acs_facts.json`. It accepts a phrase only when it knows all of it. Two
  values for one thing, or an unread clause with the same kind of word, mean «لم نفهم» with a field to fill. The drawing takes facts, never text.
- There is no Python copy of that reader. Only the number and negation tables are used in both languages, with one equality test.

### 4.8 Seconds, money, failure

**Seconds.** 5–25 (est.; to be measured in step 2). The server ends the request at 45. The page shows the seconds.

**Money**, US cents per description at the list prices in the code; token counts are estimates:

| tokens in / out | default text service (2/10 USD per million) | design service (4/20) | second text service (8/40) |
|---|---|---|---|
| short 3,000 / 1,200 | 1.8 | 3.6 | 7.2 |
| long 4,500 / 3,000 | 3.9 | 7.8 | 15.6 |
| limit 8,000 / 6,000 | 7.6 | 15.2 | 30.4: the output is cut to fit |

The reply limit is calculated so that one reading can never cost more than its 20-cent hold, whatever the service. Ledger path `reading`, USD 5 a day, one job per
project and 60 edits and readings per account a day all stay as they are. USD 5 pays 64–277 readings a day. The same text and type in the same project uses the
stored reading, free. Next to the last measured villa (USD 0.59) this adds 3–13 %.

| what happens | what he sees | what binds him |
|---|---|---|
| failed, cut, over 45 s, day limit reached, all job places busy, text too long | «تعذّرت قراءة وصفك آليًا الآن»، then «ابدأ بوصفي كما كتبته» or «أعد المحاولة» | only what he typed. The judge still compares the design with his text and advises |
| the outcome of the request is unknown | the same | the same; the hold stays at 20 cents |

He needs only to choose the type if his text names none, so that a closed type cannot start. ACS does not pay for a second try unless he presses.

### 4.9 How code measures a fact

Existing measures stay (`_measure`, `clear_room_size`, `setbacks`, `acs_plan_review`). New: rooms and flats on **each** repeated storey, rooms in **each** flat (by
`unit_id`), stalls for each flat, building ratio. The note names the storey, the flat, the room and what to do. `min`, `max` and "about" are kept. What cannot be
measured is said to be unmeasured, never passed.

## 5. The steps (each released alone, in this order, after round 1 is merged)

### Step 1. One ruler, and patterns lose their power
*No AI request added. Closes the harm.*
- **Files:** `tests/reading/` (corpus, `score.py`), `test_reading_score.py`, `test_reading_harm.py`, `acs_brief_check.py` (`check`, `_fleet_check`, `judged_key`,
  `footprint`, `setbacks`), `acs_brief_judge.py` (rule 5 «إن شككت فاكتب "right"» becomes "unsure"; "right" is kept on the version), `acs_workspace_service.py` (1230–1262,
  1475, `accept_design_value`, new «لم أقصد هذا» and «هذا ما أردته»), `acs_designer_workspace.py` (`before_design`, `accepted_doubts`, setbacks at 742–766), `design-start.mjs`,
  `brief-review.mjs`.
- **What changes:** the last row of table 4.5. Refusals before the start compare typed or tabled values only. The page sends only typed values, so its reading no
  longer replaces the server's. Setbacks: read `setbacks_regulatory` and the streets through round 1's `street_sides`; a basement past the line is advice that names it, stated as our assumption.
- **Deleted:** `_READ_METRICS`; the limits of `ACCEPTABLE` for a wrong reading; the pattern refusals; pattern values told to the designer as "held".
- **Tests:** 384 sound plans; the mirror (a missed fact that is typed, or that the judge calls "right", still stops); a planted wrong reading of each kind stops nothing.
- **Closes:** 13, 15, 28, 30. **Ends the stop or refusal, not yet the misreading, of:** 1–3, 5, 6, 10, 14, 17–20, 23–26, 29, 33.
- **Success:** sound plans blocked 44 → 0. On the 72 held buildings (`reviews.py`, `revdiff.py`) no new stop. Today's score recorded.
- **Way back:** revert.

### Step 2. The facts file, the guards and the AI reading, switched off
- **Files:** new `acs_facts.json` (kinds, scopes, roles with their written forms, units, numbers, negations, labels, and the metric each kind becomes; built from
  `acs_room_words.json` and `acs_programs.json`), `acs_facts.py` (guards, facts to rows), `tools/build_facts.py --check`, `acs_brief_reader.py` (every type, quotes, "ruled out",
  limits 8,000 / 6,000), `acs_anthropic_text.py` (a model argument), `acs_spend_ledger.py` (the limit from the ceiling), `_measure` (4.9), `Dockerfile`, `render.yaml`
  (`ACS_READING_FACTS`, default 0). `acs_brief_check` does not import `acs_facts`, so the sandbox mounts stay as they are.
- **Deleted:** nothing yet.
- **Tests:** `test_facts.py`: invented quote, changed number, lost scope, missing negation, cut reply, an instruction hidden in the text; the worst cost never above 20 cents
  for each service; the new measures on small plans.
- **Then one paid measurement, with the owner's yes** (section 8). The replies are kept as files and replayed free in CI.
- **Closes:** none alone.
- **Success, the gate for step 3**, on 104 texts nobody tuned on: wrong after the guards ≤ 1 % of facts and none in land, storeys or negations; left out without a word ≤ 2 %; right
  ≥ 95 %; 9 of 10 replies under 25 s. If it is missed, the switch stays off and customers keep step 1.

### Step 3. One list before the start, stored with the version
- **Files:** `design-start.mjs` (the list), `connected-workspace.mjs` (calls only), `brief-reader.mjs`, `brief-review.mjs`, `acs_workspace_http.py`, `acs_workspace_service.py`,
  `acs_designer_workspace.py` (`design_command` takes `facts`; the server runs the guards again), `acs_brief_check.py` (`rows_for`, `current_rows`: rows with the mark are returned as
  stored), `acs_brief_frame.py` (the list instead of its own readings).
- **What changes:** «صمّم» and the quick generator's table call the reading; an uploaded plan does when it has a description.
- **Deleted:** nothing while the switch can go back; the old start stays behind it.
- **Tests:** ready, slow, failed, day limit, busy; same text twice is one request; field against text; a changed line; start without answering; an old version without the mark;
  `test_reading_start.cjs` in the browser, phone size included.
- **Closes for signed-in customers:** 0–11, 14, 17–29, 33–36, 41.
- **Success:** no pattern runs for a version with the mark (counted in the test). Live, per kind and without his text: the share of «غيّر», «لم أقصد هذا» and «أقبل»; fewer than 1 start in 20
  without a reading; median wait.
- **Way back:** the switch.

### Step 4. Everything after the start uses the list
- **Files:** `acs_brief_judge.py` (receives the numbered lines; answers right, misread or unsure for missed ones, and judges only what code cannot measure), `acs_edit_changes.py` and
  `acs_understand.edit_request` (the edit's reply names the facts it changed, beside `chat_outcome`: no extra request), `acs_plot_rules.py`, `acs_residential_manifest.py`,
  `warehouse_planning.py`, `acs_dwelling_zoning.py`, `acs_villa_program.py`, `acs_floor_program.py`, `acs_plan_bridge.py`, `acs_type_review.py`, `acs_residential_access.py`,
  `acs_apartment_quality.py`. One module per commit.
- **Deleted:** `follow_chat_request` for versions with the mark; `text_checks`, where patterns contradict the AI.
- **Tests:** each module gives the same plan from the list as it gave from a text it read rightly; an edit's fact replaces the old line of that kind and scope only.
- **Closes:** 12, 16, 38, 39, 40.
- **Success:** the CI list of functions that read text with `re` falls below today's (about 76, ai-first's count). No new stop on the 72 buildings.

### Step 5. The visitor's one reader
- **Files:** `core/facts-reader.mjs` (about 150 lines, ceiling 300), `generated/facts.mjs`, `local-apartment.mjs`, `viewer.js`, `household.mjs`, `workspace-ui-wiring.js` (193 bytes left:
  calls only), `guest-workspace.js`.
- **What changes:** «قرأنا من وصفك: …» and «لم نفهم: «…». لن يظهر هذا في الرسم المجاني، ويقرؤه المصمم كاملًا بعد التسجيل». Something ruled out never stops a drawing.
- **Deleted:** the number, negation, land and warehouse patterns in `viewer.js` and `local-apartment.mjs`.
- **Tests:** the corpus score for the page; zero paid requests; a warehouse without what he refused; numbers and negations equal in both languages; an older iPhone engine reads the file (no lookbehind).
- **Closes:** 31, 32, 37, 42–46, and the visitor's half of 8, 12, 27 and 29.
- **Success:** on the 104 unseen texts, wrong ≤ 1 in 100 facts, every unread number or negation listed, right not below today's page.

### Step 6. Delete the old readers
- **Starts when** step 3 has run 14 days and fewer than 1 start in 20 lacked a reading. One file per release.
- **Order:** 1) the reading half of `brief-program.mjs`, `brief-decisions.mjs`, `building-type.mjs`, `plot-rules.mjs`, and the «قراءة ذكية» button; 2) the text readers in the modules of step 4 and
  `acs_room_dimensions.py`; 3) last, in `acs_brief_check.py`: `extract` and its readers, `absent_rows`, `cap_rows`, `with_absent`, `unread_items`, `plot_conflict`. The measuring half stays.
- **Old versions** keep the rows stored with them, as advice. They were advice since step 1, so no verdict changes. Nothing stored is rewritten.
- **Tests:** a phrase test goes only after its sentence is in the corpus with its expected fact or "not understood". Measuring tests stay. The suites on briefs, negations and words
  are 9,568 lines today; part of them go.
- **Success:** no caller left (`grep`); wrong and right in the score unchanged; about 8,000–10,000 lines fewer (est., ai-first).

## 6. The corpus that replaces the phrase tests

- **For comparing readers:** the 320 of ai-first and the 384 of journey-first, 704 in all: formal, Saudi dialect, lists, forms, typing errors, both digit sets, number words, negations, counts for each floor and
  each flat, and villa, duplex, apartments, rest house, hotel, office, school, clinic, shops, restaurant, mosque, warehouse, cold store and factory.
- **For the truth, never used for tuning:** the audit's 60, once checked that none is a customer's own text, and my 44. A few new ones are added each month by someone who has not seen the
  tables. A real misreading enters only as a rewritten text, never as a new rule.
- **Score for each kind:** right, asked, listed as not understood, **left out without a word**, **wrong**. In CI, wrong and left-out may never rise. Right may fall only with a reason in the commit.

| before (reran today) | facts | right | wrong |
|---|---|---|---|
| server, 320 texts | 2,164 | 1,351 (62 %) | 184 (9 %) |
| page, 320 texts | 2,164 | 1,094 (51 %) | 120 (6 %) |
| server with what the page sends, 384 texts | 2,631 | 1,554 (59 %) | 68 rows |
| server, my 44 unseen | 138 | 74 (54 %) | 11 rows |

## 7. What I would not do

- No new pattern or word list for one more sentence. No Arabic grammar, and no Python copy of the visitor's reader.
- No AI request while he types, none for a visitor, no second AI reading to check the first, no silent paid retry.
- No AI verdict on sizes, counts, setbacks, doors or exits. Code measures them.
- No facts taken from the review after the design (journey-first's step 2): he would see the misreading only after paying with his time, and the design would already be in front of the reader.
- No refusal of a start because of a reading. No stricter rule on versions held today, no rewriting of them, no database change, no raised money limit.
- No big switch: step 6 waits for evidence.

## 8. What only the owner decides

**One paid measurement in step 2 and the running cost.** 104 unseen texts on the default text service: USD 1.9–4.1 (est.). Only if that misses the gate, 60 of them on the design service: USD 2.2–4.7. Ceiling
**USD 9**. After that, 2–8 cents for each description read. Everything else here is a product detail that ACS can settle.

## 9. Risks

| risk | what holds it |
|---|---|
| The AI misreads a scope with a true quote | the scope is written in the line; G5 asks; the judge can excuse; one press |
| He starts without reading the list | the same exits; the shares of «غيّر» and «لم أقصد هذا» show the live error rate |
| Between steps 1 and 3 a real miss is only advice where no judge runs (quick generator, uploads, edits, the managed route) | it is said, with «هذا ما أردته»; typed values and the table still bind. Keep the gap short |
| The wait before each design | 45 s at most; measured before the switch goes on |
| A reading takes one of the server's job places (3 on the present plan, by a comment in the code) for up to 45 s | when busy, he starts as written; watch the count of such starts |
| Both corpora were made by the authors of the readers | the gate uses only the 104 texts nobody tuned on |
| Round 1 changed the same files | start from the merged branch; run the 72 buildings again first |

## 10. For other lanes

- **facts:** confirm that `street_sides` reads all three stored shapes, then step 1 only adds `setbacks_regulatory`. The basement and setback line needs a source before it becomes a rule.
- **jobs:** a reading ends at 45 s and releases its place; a stored reading is used again for the same text.
- **trust:** the reading sends the same description to the companies already named; check that the privacy page covers a reading before the design.
- **member, visitor:** the two buttons in the review and the visitor's «لم نفهم» box.
- **integrator:** `ci.yml` (`test_reading_score.py`, `test_reading_harm.py`, `test_facts.py`, `test_facts_reader.mjs`, `test_reading_start.cjs`, `build_facts.py --check`), `KNOWN-ISSUES.md`, size report.

Finding numbers are positions in `/dev/shm/fix/reading.json`, from 0. All 47 are placed: step 1 closes 4, step 3 closes 30, step 4 closes 5, step 5 closes 8.