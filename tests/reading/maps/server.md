# Server map: where a word-pattern reading can stop, replace, drop, tell or repair (code e8f84143)

Read only: `/home/user/wt/r1`. All texts and buildings are invented. Scripts are in `maps/proofs/`, run with
`bash maps/proofs/run.sh maps/proofs/<file>`. The "right building" in most proofs is the test fixture villa
(20 x 30 m land, storeys L0, L1 and an upper annex, parking 2, one car gate, a lift), with its two stalls made 5.5 m deep.
With the words «فيلا سكنية لعائلة.» it is approved with no issue (`srv_villa0.py`). Each case adds one ordinary sentence.

Marks: PROVED = run here. READ = read in the code, not run.

## 0. Typed or read: what the code knows today

| source_id | who writes it | can be a misreading? |
|---|---|---|
| `brief:text` | every server `extract()` row; every page row whose number the page's patterns found in the words | yes |
| `brief:form` | page only: a box or table value that is NOT in the words | no, he typed it |
| `chat:edit` | `follow_chat_request`: words of a written edit, read by the SAME patterns | yes, but the code treats it as his |
| `review:owner`, `designer:building` | an accepted value, old imports | no |
| `brief:program`, `brief:villa-program` | the quick path's table programs | from boxes |

Four holes in that mark, all of which step 1 meets:

1. **A typed value that equals the words is saved as `brief:text`.** The designer page (`buildStatedProgram`) also sends
   `brief:text` for a blank box. So `brief:text` means "typed and also said" or "only read". The server cannot tell which.
2. **On the designer path only land width, land depth and storeys travel as rows.** All his other boxes (rooms, sizes,
   parking, setbacks, table rows) are written into the brief as plain sentences and read back by the server's patterns:
   they arrive as `brief:text`. If step 1 simply makes every `brief:text` row advice, those typed boxes become advice too.
3. **Some readers make no row at all**: fences, gates, stalls (`acs_site_features`), forklifts, trucks (`warehouse_planning`),
   closed type, dwelling kind, "zoning", landing, guest WC, kitchen wall, ruled-out storey. There is nothing to look at to
   learn who said it.
4. `acs_plot_rules.resolve` stamps `setback_sources`, `street_source`, `street_width_source` = `'user'` for a value read by
   a pattern, the same as for a typed one (PROVED `srv_quick.py`). Only `villa_units.source` says brief or user.

`BRIEF_SOURCES = (brief:text, brief:form)` (acs_brief_check.py:5596) treats the two alike. The only place that names
`brief:form` for a different result is wording: acs_brief_check.py:3304.
`judged_key` (5823) is the only place where the source changes power: only `brief:text` (or a row with no source) may be
called misread, and only for the metrics in `_READ_METRICS` (5818).

## 1. Three things that will defeat a repair made only in acs_brief_check.check

**1a. Hidden twins.** With `BC.check`'s findings silenced (`srv_hidden.py`), the same wrong reading comes back under another code:
- «بيت أخي بدون ملحق.» REQUIREMENT_MISMATCH -> `UNASKED_STOREY` (acs_dwelling_zoning.py:427 `ruled_out` -> acs_type_review.py:434).
- «وللضيوف 6 مواقف خارج السور» REQUIREMENT_MISMATCH -> `SITE_STALL_COUNT` (acs_site_features.py:1111).

**1b. A right judgement is thrown away.** In the second case a judge that answers "misread" removes the parking row's finding,
the twin SITE_STALL_COUNT appears, `_judged` (acs_workspace_service.py:1898) sees a new kind of finding and raises
JUDGEMENT_CHANGES_REVIEW: the whole judgement is discarded, its other verdicts included (`srv_stall.py`).

**1c. The admission forgets the type he chose.** acs_designer_workspace.py:1570 builds `admitted` without `building_type`, so
acs_workspace_service.py:2471 reads the type from the words again. A paid design whose file names no type is refused
TRIAL_TYPE_CLOSED although he chose «مكاتب» and the start was accepted (traceback in `srv_paid_type.py`). Same omission at
acs_designer_workspace.py:3127 (READ). The chooser's line «نوع المبنى: مبنى مكاتب» in the brief saves it; «نوع المبنى: مكاتب» does not.

## 2. Before the start: refusals

| where | reader | wrong reading and result (PROVED unless marked) | way out | must change |
|---|---|---|---|---|
| acs_designer_workspace.py:897 `stated_requirements`; quick acs_workspace_service.py:1182 `generation_command` | `plot_conflict` acs_brief_check.py:1340 | typed 20x30; «بيتنا الحالي على أرض 15 × 20 م» -> BRIEF_FIELDS_CONFLICT | designer: "as written"; quick: none, edit the words | compare typed values with typed values only |
| same two | `extra_level_conflict` acs_brief_check.py:656 | typed 2 storeys; «والجار عنده غرفة شغالة بالسطح» -> BRIEF_EXTRA_LEVEL_UNCLEAR | designer yes; quick none | tell, do not refuse |
| acs_designer_workspace.py:795 `fit_refusal` (quick calls it too) | `_setbacks`, `stated_plot_m`, room sizes | «عمارة الجار ارتدادها 9 م من كل الجهات» on 20x30 -> BRIEF_SETBACKS_LEAVE_NO_ROOM | designer yes; quick none | refuse on typed setbacks and land only |
| acs_designer_workspace.py:725 `details_question` | `level_count`/rooms not read, or read as `stated_none` | «فيلا دورين، ما نبي دور ثالث الآن…» -> BRIEF_NEEDS_DETAILS though he wrote the storeys | yes | not read is not "not said" |
| acs_designer_workspace.py:593 `closed_types_refused` -> acs_type_scopes.py:306/320 | `acs_programs.closed_vocabulary` | «مجمع مكاتب لشركة تدير عيادات أسنان» -> TRIAL_TYPE_CLOSED, "as written" refused too; «بلا عيادات» also closes it | choose the type | ask, never refuse, unless he chose the closed type |
| acs_workspace_service.py:1139 `_building_type` | `read_type` tie | «فيلا لعائلة يملك صاحبها فندقًا ومطعمًا» -> TYPE_CHOICE_NEEDED | choose the type | acceptable question; needs no change if one press answers it |
| acs_plot_rules.py:728/783 `fields_conflict` | streets, setbacks, parking, width | his box 2 stalls; «وللضيوف 6 مواقف خارج السور» -> BRIEF_FIELDS_CONFLICT; his box front 4; «ارتداد بيت الجار الأمامي 8 م» -> same | "as written" works | his box wins, the words are told |
| acs_plot_rules.py:853 `resolve` | `dwelling` 306, `villa_units` 351 | «مبنى سكني لعائلة. نسكن الآن في شقة بعمارة» -> PLOT_PARKING_COUNT_REQUIRED (taken as flats) | type a stall count | kind from his choice |
| acs_workspace_service.py:1162 `_quick_draws`, :1271 `_villa_bathrooms_preflight`, :1287 `plot_rules` | type and dwelling by words | READ: QUICK_TYPE_NOT_DRAWN, VILLA_BATHROOMS_TOO_FEW, INVALID_PLOT_RULES | change type or table | kind from his choice |
| acs_workspace_service.py:1367 `refuse_closed_head` | brief of the saved version | offices for a dental company, file names no type -> every written edit refused | none on that version | use the version's chosen type |

## 3. What the designer is told

| where | proof | must change |
|---|---|---|
| acs_designer_workspace.py:547 `accepted_doubts` -> acs_brief_frame.py:118 «فالتزم بها» | «أهدم بيتًا شعبيًا كان من دور واحد، وأبني مكانه فيلا لعائلتي على أرض 20 × 30 م. عمارة الجار ارتدادها 9 م…» started as written: held = «أبعاد الأرض: 20 × 30 م», «عدد الأدوار: 1» (`srv_held.py`). He never asked for one storey | held = typed values only |
| acs_brief_frame.py:65 `frame` | «الجار عمل سور جزئي … ولم يعجبنا» -> «السور المطلوب جزئي … ضع site.boundary_wall=false» (`srv_told.py`): his own full wall is ordered away | no reading as an order |
| acs_design_rules.py:468 `text` | villa + «نسكن الآن في شقة بعمارة فيها 12 شقة» -> «meta.type is exactly "apartment"», smaller bedrooms, 65% cover, wider stair; school for boys + a girls' school next door with 24 classes -> a 24-class girls' school programme; «مخزن أدوية لصيدليات» -> shop rules | rules from the chosen type |
| acs_openai_design.py:87 `services` | READ: the type read from words also picks the AI service | same |

`as_written` also tells the designer that where a line of the form contradicts his prose, the prose wins. So on this path a typed
box loses to a sentence. READ, acs_brief_frame.py:118.

## 4. Approval

Path: acs_plan_review.py:1368-1695 `review` -> `_program` (1380), acs_brief_check.py:5859 `check`, site, dwelling, type and warehouse checks.
`accept_design_value` (acs_workspace_service.py:725) is his press; it takes ACCEPTABLE metrics plus land sides and storeys. After it the
villa is approvable (`srv_press.py`: annex, guests' door, majlis size). Scripts: `srv_villa1.py`, `srv_ruled.py`, `srv_check.py`.

| finding | sentence added to a right villa | press | judge |
|---|---|---|---|
| `stated_plot_m` | «بيتنا الحالي على أرض 15 × 20 م» (land not typed) | no | no: dead end |
| `level_count` | «بيت شعبي أهدمه وكان من دور واحد» | yes | no |
| `stated_room_size_m` | «مجلسنا الحالي 4 × 5 م» | yes | no |
| `stated_setback_m` | «الجار ترك ارتداد 7 م من جهتنا» | yes | no |
| `stated_space_absent` | «بيت أخي بدون ملحق», «بيت عمي بدون مصعد» | yes | no |
| `stated_parking_count` | «وللضيوف 6 مواقف خارج السور» | no | may, but see 1b |
| `stated_room_count` | «بيت أختي فيه 7 غرف نوم» | yes | may |
| `stated_space_present` | «عند خالي … صالة سينما … ولا نريد شيئًا منها» | yes | may |
| `stated_entrance_side` | «مدخل الضيوف في بيت الجار منفصل من الشرق» | yes | may |
| `stated_pool_size_m` | friend's pool 6x12 against 3x7 (`srv_check.py`) | no | no |
| `stated_clear_height_m` | old store 12 m against 7 | no | no |
| `stated_dock_count` | «مستودعنا القديم كان فيه 6 أرصفة تحميل» (`srv_wh.py`) | yes | may |
| forklifts (5763) | old branch had 4 | no | may |
| SITE_BOUNDARY_MISSING | «الجار بنى السور بارتفاع 4 م»; even «لا أدري هل نحتاج سورًا» | no | never asked |
| SITE_GATES_CAR | «بيت أهلي له 3 بوابات سيارات» | no | never asked |
| SITE_STALL_COUNT | twin of parking | no | never asked |
| WAREHOUSE_TRUCKS_OUTSIDE_PLOT (warehouse_planning.py:3346, 599) | he delivers by «دينات»; «عند جارنا تريلات تسد الشارع» -> truck length 12 becomes 16.5, 14 m yard blocks. With no truck named, 16.5 is assumed and blocks as well | no | never asked |
| VILLA_MAJLIS_FAR, VILLA_GUEST_WC_MISSING, VILLA_KITCHEN_INTERIOR (acs_villa_program.py:824, 831, 839), PLOT_ZONING_* and landing (acs_plot_rules.py:2441, 2508) | «في شقة صاحبي المجلس عند المدخل» turns the advice into a block (`srv_zoning.py`, `srv_villa_rules.py`; kitchen and landing: the flag is proved, the block is READ) | no | never asked |
| UNASKED_BASEMENT / UNASKED_STOREY | twin of `space_absent` | no | never asked |

`word_findings` (1865) only sends findings that carry a requirement row (or the forklift id), so everything marked "never asked"
cannot be excused by any judge. The judge exists only on the one-request designer path: not on the managed route, the quick
generator, uploads or edits. Its rule 5 (acs_brief_judge.py:51) answers "right" when in doubt.

Uploaded plan: `stated_rows` (1051) reads only absence, storey cap, shapes; still blocks: «هذا مخطط فيلتنا، اقرأه كما هو. بيت عمي
بدون مصعد.» on a drawing with a lift. `_with_absent` (acs_brief_check.py:5687) adds that row at every review, so versions already
saved with no row block too (`srv_upload.py`).

## 5. Replaced and dropped

- **Written edit**, acs_brief_check.py:6379 `follow_chat_request` (called at acs_plan_bridge.py:1463). The edit is only about a window:
  «في بيت أهلي مطبخ 3 × 3 م ضيق، فاجعل نافذة مطبخنا أعرض.» His typed kitchen 4.7 x 3.2 (`brief:form`) becomes 3 x 3 (`chat:edit`) and the
  unchanged kitchen now blocks. Same for typed parking 2 -> 4 and typed land 20x30 -> 25x30. Typed storeys 3 are REMOVED and replaced by a cap
  of 2 («فيلا أخي بدون دور ثاني»). A line is written into the brief as his request, and `chat:edit` can never be judged misread
  (`srv_edit.py`). This is the only place that destroys a typed value for good.
- acs_brief_check.py:5646 `held_to_its_words`: replaces a number by the one its own evidence line states (3 -> 2 for evidence
  «فيلا أخي من دورين»), or drops the row when the line states several. A `brief:form` line written by the page always agreed in my five
  cases, so the risk is `brief:text` rows only.
- acs_brief_check.py:5687 `_with_absent`: a `space_present` row of `brief:text` gives way to the absence row. READ for the swap, PROVED for the addition.
- acs_plot_rules.py:792 `_from_brief`: a neighbour's street, width or setback fills his empty boxes as `'user'`. «الشارع الشمالي عرضه 40 م لكن بيتنا
  يفتح على الشارع الجنوبي» -> main street N, front setback 6 m on the wrong side; «ارتداد بيت الجار الأمامي 16 م» on 20x24 -> 6.3 m left to build in.
  «فيلا … نسكن الآن في شقة ضيقة» -> villa_with_units.
- acs_apartment_quality.py:103/114: 5 storeys of flats, «عمارة صاحبي بدون مصعد والناس تشتكي» -> the assumed lift is dropped (`srv_quick2.py`).
- warehouse_planning.py:395 `_truck_doors`, 654 `street_side`: READ; my one sentence about a neighbour's truck doors was not read.

## 6. Repairs of a right plan

- acs_shape_apply.py:500 `apply_shapes`: «مجلس بيت أخي جداره الخارجي منحني» -> a half-round bay 2.43 x 0.77 m is built on OUR majlis and the plan is
  approvable, so nothing stops it; «في بيت عمي صالة بجدار مائل ولا نحبه» and «خالي عمل نافذة بارزة» do the same (`srv_change.py`).
  It is told as «رُسم ما طلبتَه»; no question and no press comes first.
- acs_workspace_service.py:1909 `correctable` -> 2212 `correction_gate`: with a judgement that says nothing is misread, the PAID correction is asked
  to make the majlis 4x5, the land 15x20, setbacks 7 m, remove the annex, make 7 bedrooms, move the guests' door (`srv_correct.py`).
  Findings the judge may not touch are sent whatever it says, because the list keeps `key: None`: a judge that excuses all it is shown
  still sends the old land, the old majlis size and the removed annex (`srv_press.py`).
- acs_room_dimensions.py:566 `generated_proposals`: the wrong size becomes «مقاس مقترح» on his room and waits for his yes. No room moves by itself. PROVED.
  `clear_sizes_version` (864) enlarges rooms toward it when he presses. READ.
- acs_self_heal.py:446 `_held_reasons`: a free repair that would break a pattern row is held back for his yes. READ.

## 7. Not found harmful

Typed land against an old house at REVIEW (typed wins; only the start refuses). Relative's pool in prose, neighbour's flats, old kitchen area,
a doctor's villa, rent, budget and land for sale: villa still approved. acs_life_safety and acs_edit_changes read no words themselves;
acs_life_safety.py:1052 only uses the dwelling kind found from words.

## 8. Not checked

- The page's own patterns and what it refuses before calling the server (other maps); I read only how it marks rows.
- A whole quick generation with a faked provider: the prompt's pattern values (stated sizes, truck court, street, lift) are READ.
- A real upload through the reader job; only `stated_rows`, the review and `BC.check` were run with an upload command.
- `accept_repair`, `clear_sizes_version`, `heal` with a pattern row, the truck doors, `QUICK_TYPE_NOT_DRAWN`, `VILLA_BATHROOMS_TOO_FEW`,
  the edit bridge as a whole (only `follow_chat_request` was run), a real judge or correction (no paid request).
- acs_floor_program, acs_villa_program (other than `check`), acs_residential_manifest, acs_apartment_quality.repair, acs_type_review packs other than
  the school rules told to the designer: searched for word readers, not read line by line.
- How often each wrong reading happens in real descriptions: no counts were made.
