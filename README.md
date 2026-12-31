# AI Construction Studio (ACS)

This file says what the system is and where each thing lives. It holds no counts,
no list of routes or modules and no list of open issues: a copy of those here is
wrong by the next month. They are read where they are kept:

| Question | Read |
| --- | --- |
| Working rules, layout, how to run a test | [`CLAUDE.md`](CLAUDE.md) |
| Something is broken in production | [`docs/RUNBOOK.md`](docs/RUNBOOK.md) (Arabic) |
| What is known to be wrong or limited | [`KNOWN-ISSUES.md`](KNOWN-ISSUES.md) |
| Which tests guard a pull request | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) |
| What production is set to | [`render.yaml`](render.yaml), [`netlify.toml`](netlify.toml) |
| What the server answers | `/openapi.json` of the running server, and `GET /version` for its commit |
| What a module does | the first lines of the module itself |

`tools/check_doc_claims.py`, run by CI, fails when a file named in this README,
in the runbook or in `CLAUDE.md` no longer exists, and when a package version or
a crawler rule quoted there is not the one in use.

---

## 1. Product description

ACS turns a natural-language description of a building into a structured,
inspectable building model, and then into 3D geometry, drawings, schedules and
BIM exchange files.

The user writes a description (for example a villa, a warehouse, an office
floor). A language model converts that description into **Building JSON** — the
canonical model. Every layer downstream reads that model and derives something
from it: architectural elements, structural representation, MEP representation,
fire-and-life-safety topology, a visual scene, a walkable runtime scene,
documentation sheets, and an IFC4 exchange file. No downstream layer writes back
into the model.

The product speaks Arabic:

- The page (`public/index.html`) is Arabic and right-to-left
  (`<html lang="ar" dir="rtl">`), with English used for product names and technical
  identifiers. Every message a user can see is plain Arabic.
- Source comments and module docstrings are Arabic in older modules and English
  in newer ones.
- Model identifiers, JSON keys, API field names, error codes and log fields are
  English and ASCII.
- Descriptions submitted for generation may be Arabic or English.

What ACS does **not** do. No module in this repository performs these tasks,
and the product says so to the user. This is a statement of scope: the test
suites check parts of the wording and of the code paths, not every case.

- No structural design, no load calculation, no sizing.
- No MEP design or system calculation.
- No fire engineering and no evacuation simulation.
- **No regulatory or code-compliance determination of any kind.** `acs_rules.py`
  is a rules *engine* with no regulatory content; `acs_occupancy.py` carries
  synthetic classifications only. Nothing in this repository claims that any
  produced model is compliant, approved, safe or permit-ready.
- No accessibility (wheelchair) check. The review does not test ramps, door
  widths or turning circles for accessible use (`KNOWN-ISSUES.md`, ENG-07).

### How a signed-in design is made

A signed-in member's design comes from one of three paths. All are saved through
the same step, `acs_workspace_service._admit_generated`: the same plot rules,
the same geometry review and the same requirement rows apply before a version
is saved.

- **The full design, asked as one request.** `acs_openai_design.services` lists
  which of the two text services are asked, and in what order, by the building
  type (`SECOND_TYPES`). When none of them can start it, the agent session draws
  it.
- **The full design, as an agent session** (`acs_agent_designer.py`): the older
  and slower path, used for an uploaded plan and when the first path cannot be
  used. `acs_designer_workspace.py` admits either result into the workspace and
  owns the limits: free designs per account (`PER_ACCOUNT`, counted from
  `TRIAL_SINCE`), one spending cap for all accounts together over 24 hours
  (`ACS_DESIGNER_DAILY_CAP_CENTS`), and the owner and QA accounts in
  `ACS_DESIGNER_USER_IDS`, which are not counted.
- **The quick generator** (advanced section): `acs_workspace_service.py` asks a
  language model for a layout, openings and repairs, with the hourly and daily
  limits of `acs_rate_limit.py` (`ACS_RL_*` in `render.yaml`).

Every paid request is booked first in the spend ledger (`acs_spend_ledger.py`,
`supabase/migrations/`). Ready examples open without a paid call and are not
counted. Which company receives what is said to customers in
`public/privacy.html`, and `tests/remediation/test_privacy_statements.py` holds
that page to the code.

---

## 2. Current status

A working product, in service at the address in §15, for concept design only. A
visitor uses it without an account and keeps the draft in the browser; a
signed-in member's projects, versions, requirements and approvals are kept in
Supabase. [`docs/CURRENT-STATUS.md`](docs/CURRENT-STATUS.md) says what each kind
of evidence covers.

---

## 3. Architecture

```mermaid
flowchart TD
  U["User"] --> PAGE["public/ on Netlify: static page"]
  PAGE -->|"/v1/auth/*"| GW["acs_auth_gateway.py"]
  PAGE -->|"/v1/projects/*"| WS["acs_workspace_http.py"]
  PAGE -->|"/v1/understand, /v1/edit"| API["acs_understand_api.py"]

  subgraph Render["Render: one FastAPI service (Dockerfile)"]
    GW
    WS --> SVC["acs_workspace_service.py"]
    WS --> DW["acs_designer_workspace.py"]
    API --> UND["acs_understand.py"]
    SVC --> ADMIT["_admit_generated: plot rules, review, requirements"]
    DW --> ADMIT
    ADMIT --> STORE["acs_supabase_plan_store.py"]
  end

  GW --> SB["Supabase: accounts, projects, versions, jobs, files"]
  STORE --> SB
  DW --> LLM["Two text services: acs_openai_design.py picks the first"]
  SVC --> LLM
  UND --> LLM
```

The visitor's studio runs in the browser alone: `public/app/ui/local-studio-entry.mjs`
loads it, and its engines are browser mirrors of the Python modules (§4).

---

## 4. Frontend

`public/index.html` is a shell: markup, one inline import map, classic boot
scripts and one module entry. It has no executable inline JavaScript, no
`<style>` block and no `style=` attribute; the strict policy in §16 depends on
that.

- **Boot scripts** (`public/app/boot/`) run before the modules: the API origin
  and the official site addresses (`api-base.js`), the build stamp
  (`build-info.js`), the sign-in gate (`engine-guard.js`), and accessibility and
  styling helpers.
- **`public/app/main.js`** is the account route. It is light and loads no 3D.
- **Three more routes load on demand.** Each is declared in a list that the
  tests check: the visitor's studio (`tools/frontend_local.txt`), the 3D viewer
  (`tools/frontend_viewer.txt`) and the optional panels
  (`tools/frontend_lazy.txt`).
- **`public/app/generated/`** holds the browser mirrors. `tools/build_*.py`
  writes them from the Python modules and the `acs_*.json` specs, between
  markers inside each file (§17).

Two rules make the split safe, and `tests/remediation/test_module_graph.js`
tests both: the first-party import graph has no cycle and every edge points
backwards in `main.js`'s order (forward references go through
`late-bindings.js`), and a name assigned from another module lives on
`shared-state.js`, because an ES import binding is read-only.

`tools/frontend_split.js` owns the module wrappers (imports and exports).

---

## 5. Backend

`acs_understand_api.py` is the FastAPI application. Three groups of addresses
answer on it:

- its own routes: health, readiness and version, the owner's `/admin/*`, the
  visit counter and the older `/v1/understand*` and `/v1/edit` generation routes;
- the signed-in workspace under `/v1/projects`, served by
  `acs_workspace_http.py` as middleware, so its addresses are **not** in
  `app.routes` or `/openapi.json`;
- sign-in under `/v1/auth`, served by `acs_auth_gateway.py` in the same way.

An older generation request passes, in order: the origin allowlist, request
logging (`acs_logging.py`), rate limiting (`acs_rate_limit.py`), upload checks
(`acs_upload_security.py`), then a cancellable job (`acs_generation_job.py`)
that runs `acs_understand.py`, and `acs_validate.py` on the result. A workspace
job is recorded in the database first and followed by the page.

Every failure path returns the unified error envelope from `acs_api_errors.py`,
including the `504 ACS_TIMEOUT` deadline, so a client always receives classified
JSON rather than a dropped connection.

`acs_generation.py` derives every stage ceiling of the older generator from one
declared output budget.

---

## 6. Canonical model concept

The canonical model is **Building JSON**. Its shape, as used throughout the code:

```
meta          name, type, provenance, disclosure
site          { w, d }              metres
floor_height  wall_h  wall_t        structural constants, metres
levels        [{ index, name, template }]
floors        { <template>: { rooms: [ { id, rect:[x,z,w,d], role, walls,
                                         doors[], windows[], points[],
                                         furniture[] } ] } }
```

Coordinate convention, documented in `acs_project.py` and unchanged since
phase 1: **X** = width east–west, **Z** = depth north–south with `z = 0` at the
north face, **Y** = height upward. Units are metres. Origin `(0,0,0)` is the site
corner. Level elevation is `level.index * floor_height`.

`acs_project.py` wraps this in a `PROJECT → SITE → BUILDINGS → FLOORS → SPACES`
hierarchy as a pure adapter: the phase-1 model becomes a building node inside the
project without being rewritten, and `to_project()` deep-copies so it cannot
mutate its input.

Two invariants the suites pin:

- **The unknown stays unknown.** A value the source did not state is not filled
  with zero, a default or an estimate; it is declared `NOT_SPECIFIED`. Where a
  layer needs *something* to draw, it carries a separate `render_fallback` that
  never becomes engineering data.
- **Model hash.** `acs_authoring.model_hash` and
  `acs_engineering_authority.model_hash` compute the same SHA-256 over a
  canonical JSON encoding, and the browser mirror uses the same canonical
  encoder. Identifiers are deterministic — no time, no randomness, no UUID enters
  any hash.

---

## 7. How a model changes

Two write paths, one per kind of user. Neither edits a model in place.

**A signed-in member (the server).** `PlanLockWorkspace.propose`
(`acs_plan_lock_binding.py`) builds the new version on top of the head it was
asked for, holds the locked rooms, and validates the geometry; the older version
stays as it was. `acs_supabase_plan_store.py` then saves it, and refuses it when
the head has moved meanwhile. What reaches that step:

- a design, a quick result or an import, through
  `acs_workspace_service._admit_generated` (§1);
- a written edit, a removed object and a lock, as one of the closed commands of
  `acs_plan_commands.py` (an approval is recorded on its version the same way);
- sizes, site pieces, openings and the other form edits, as named functions of
  `acs_workspace_service.py`.

**A visitor (the browser).** A written request redraws the draft kept in the
browser. An edit made in the local studio's panels goes through
`public/app/generated/authoring.js`, the browser copy of `acs_authoring.py` (the
Python module is not in the server's image, see `Dockerfile`). Each of those
edits is a classified `AuthoringCommand` moving through one pipeline:

```
command → normalise → preview on a candidate copy → validate → ready
        → explicit commit → new revision + audit entry
```

Rules that module enforces:

- There is no `setModel`, no `writeModel`, no free-path write, and no escape
  hatch. The runtime scene is ephemeral; the model is never edited in place.
- Every commit produces a new revision and an audit log entry. No silent save.
- Validation means structural coherence of the data — not code compliance, not
  safety, not adequacy.

**Engineering authority** is separated from authoring. The system holds no
engineering authority of its own:

- `acs_engineering_changes.json` is a registry of every change the system may
  make. Each rule declares `change_id`, `source_module`, `class`, `reason`,
  `changes_canonical_model`, `requires_user_confirmation`, `provenance_required`.
- Exactly two classes exist: `SAFE_NORMALIZATION` (bounded, provenance-recorded,
  never overwrites a user-stated value; e.g. `LAYOUT_ROUND_RECT` with a declared
  tolerance of 5 mm) and `ENGINEERING_PROPOSAL` (adding an exit, a sprinkler, a
  smoke detector, a door, a camera; resizing a zone; expanding the site) which
  **always** requires explicit confirmation.
- `acs_engineering_authority.plan()` produces proposals and leaves the model
  byte-identical — the hash before and after planning is the same.
- `acs_engineering_approval.approve()` routes through
  `acs_authoring.commit_transaction` and nothing else. There is no approve-all,
  an unknown proposal id is refused, and a proposal computed against a different
  revision is refused as `STALE_BASE_REVISION`.
- `acs_layout.autofix` defaults to `AUTHORITY_PROPOSE` and writes nothing; an
  unknown authority mode raises rather than being assumed.

---

## 8. BIM

`acs_bim.py` handles exchange with building information models.

- **Export:** the canonical model is written to a real IFC4 file in
  ISO-10303-21 (STEP physical file) form.
- **Import:** STEP files are actually parsed — a full text parser, not a
  heuristic. Cycles are detected on every traversal, every bound is finite and
  declared, and no remote resource is fetched.
- Imported content lands in an external *staging* model. It never writes into the
  canonical model directly; acceptance goes through an authoring command (§7)
  like any other edit there.
- No unit is guessed, no thickness is invented, and an unsupported entity is
  never impersonated as a supported type.
- An external material name is not evidence of fire resistance, a structural
  grade, or compliance.

`acs_compiler.py` compiles Building JSON → glTF 2.0, with a built-in glTF writer
(numpy only) and layered node names (`LAYER|F<level>|<room>|<detail>`). It runs
from the command line, and it is also copied into the engine image (`Dockerfile`),
where `tools/acs_plan_handoff.py` imports it on demand to derive the artifacts of
an approved, frozen revision. The plan routes never import it at start-up; the
`Dockerfile` asserts that.

---

## 9. Documentation

`acs_docs.py` derives construction documentation from the canonical model:
views, dimensions, annotations, schedules, quantities, sheets and vector output.

The governing rule: canonical layers carry a value together with its source and a
separate `render_fallback` for display. Documentation reads the **declared value
only**. A missing value is documented as unknown and is never silently replaced
by the display fallback.

`acs_workspace.py` derives the product workspace view models on the same terms —
project tree, inspector, issue centre, requirement coverage, and the operations
available for a selected element. It never edits the model; every edit goes
through an authoring command.

---

## 10. Visualization

Four layers, each strictly derived and each forbidden from writing back:

| Module | Role |
| --- | --- |
| `acs_visual.py` | Builds the visual scene from the compiled discipline models: objects, materials, lighting, cameras, environment, presentation state. Compiling it leaves every discipline model byte-identical. |
| `acs_runtime.py` | Derives a walkable runtime scene and an ephemeral runtime state: walkable surfaces, obstacles, portals, interaction capabilities, spatial index, selection, isolation, measurement, camera. One-way flow — model → coordination → visual → runtime scene → runtime state. |
| `acs_render.py` | Presentation engine: documented render request, camera, materials, lighting, presentation transforms (dollhouse, clipping, floor explode), 2D drawings (plan, section, elevation), and deterministically quantised control stores. |
| `acs_pbr.py` + `acs_archdetail.py` | Visual-quality layer (PBR material resolution with per-field provenance, lighting/shadow/environment/camera profiles with a declared fallback chain, capture data) and architectural display fidelity (detail classification, façade material subdivision, window and door assemblies, cosmetic furnishing and object library, deterministic material variation). |

The boundary these layers share: **they change how the model looks, not what the
model is.** A visual material is appearance only — not a structural material, not
a fire rating, not a thermal property. Decorative content is `VISUAL_ONLY` and is
excluded from every engineering count. An AI-enhanced image is an appearance
improvement and is never written back as engineering truth.

---

## 11. Finding a module

Every `acs_*.py` module at the root starts by saying what it does; list them with

```sh
python3 -c "import ast,glob; [print(f, '-', (ast.get_docstring(ast.parse(open(f, encoding='utf-8').read())) or '').strip().split(chr(10))[0]) for f in sorted(glob.glob('acs_*.py'))]"
```

- `acs_workspace_*`, `acs_plan_*`: the signed-in workspace and its stored plans.
- `acs_validate.py`, `acs_plan_review.py`, `acs_brief_check.py`: the checks a plan
  passes before it is saved or approved.
- `acs_agent_designer.py`, `acs_designer_*`, `acs_openai*.py`, `acs_design_*`:
  the full design.
- `acs_*.json` beside a module of the same name: its declared data, copied
  verbatim into the browser mirrors where one exists.
- `tools/`: `build_*.py` writes generated files, `check_*.py` are gates CI runs,
  `acs_plan_*.py` compile and export an approved version on the server.
- `tests/remediation/` holds the suites that guard the product today;
  `tests/phase*/` the older suites of each layer; `tests/deploy/` the deployment
  checks; `tests/production/` the live checks (§20).

---

## 12. Local setup

```sh
git clone <repo> && cd acs
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt          # anthropic, fastapi, pypdf,
                                         # python-multipart, uvicorn[standard]
cp .env.example .env                     # then fill values locally only
export ANTHROPIC_API_KEY=...             # never commit this
uvicorn acs_understand_api:app --reload --port 8000
```

Frontend, for local browsing:

```sh
bash tools/vendor.sh                     # fetch three and pdf.js into
                                         # public/vendor — needs network
python3 -m http.server 8080 --directory public
```

Node is needed only for the JavaScript suites and the browser harnesses:
`npm ci` installs `playwright` from `package-lock.json`. `node_modules` is not
committed — `.gitignore` excludes it ("Never commit node_modules") — so a fresh
checkout needs `npm ci`, with network, before any browser run.

Without `public/vendor` the page loads, the login card works and the panel
works, but the 3D viewport does not — the page shows its engine banner
("تعذّر تحميل محرّك العرض ثلاثي الأبعاد"). That is the expected behaviour of a
bare checkout, not a defect.

---

## 13. Environment variables

The variables that are tuned most, with the default the code uses. Production's
values are in `render.yaml`; the code reads more than are listed here
(`grep -rhoE "ACS_[A-Z0-9_]+" acs_*.py | sort -u`). A blank default means the
variable is unset by default and the code treats it as absent.

### Secret

| Variable | Default | Meaning |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | *(none)* | Anthropic API key. Entered in the Render dashboard (`sync: false`). Never in a file, never logged; `/health` reports only whether it is present. |
| `OPENAI_API_KEY` | *(none)* | Key of the other text service, asked first for readings, written edits and most full designs. Without it the other service does all the work. `/admin/health` (`text_services`) reports whether both are present. |
| `ACS_TEXT_PROVIDER` | *(none)* | `anthropic` sends every text request to that service: the rollback. Not a secret. |

### Model and access

| Variable | Default | Meaning |
| --- | --- | --- |
| `ACS_LLM_MODEL` | `claude-sonnet-5` | Model id used for generation. |
| `ACS_ALLOWED_MODELS` | `claude-sonnet-5,claude-haiku-4-5` | Comma-separated allowlist of models a caller may request. |
| `ACS_ALLOWED_ORIGINS` | `https://acscube.com,https://www.acscube.com,https://sprightly-selkie-d906c3.netlify.app,https://naifmusfer.com,https://www.naifmusfer.com` | Comma-separated origins, primary first. Never use `*` in production. |
| `ACS_TRUSTED_PROXIES` | `1` | Trusted proxy hops when deriving the client IP (clamped 0–16). On Render (`RENDER` set) `CF-Connecting-IP` is read first. |
| `ACS_SIGNUPS_PER_NETWORK_HOUR` | `5` | New e-mail accounts one network may open in an hour. |
| `ACS_SIGNUPS_DAY` | `200` | New e-mail accounts from everyone in 24 hours; past it the owner is alerted. |
| `ACS_DESIGNER_ACCOUNTS_PER_NETWORK_DAY` | `5` | Accounts of one network that may start a free full design in 24 hours. |
| `ACS_TRUST_X_REAL_IP` | `false` | Whether `X-Real-IP` is read at all. |

### Rate limiting

| Variable | Default | Meaning |
| --- | --- | --- |
| `ACS_RL_GEN_HOUR` | `8` | Generations per visitor per hour. |
| `ACS_RL_GEN_DAY` | `25` | Generations per visitor per day. |
| `ACS_RL_EDIT_HOUR` | `30` | Edits per visitor per hour. |
| `ACS_RL_GLOBAL_DAY` | `100` | Up to 100 counted operations across the server per UTC day. A lower API or shared database limit wins. This counts requests, not currency or all provider calls. |
| `ACS_RATE_LIMIT_BACKEND` | *(empty → memory)* | `memory` or `redis`. |
| `ACS_REDIS_URL` | *(empty)* | Redis connection URL; required when the backend is `redis`. Never echoed in any health output. |
| `ACS_RL_FAIL_POLICY` | `closed` | Behaviour when the backend fails: `closed` (reject) or `open`. |
| `ACS_RL_MAX_KEYS` | `20000` | Hard cap on tracked keys (memory backend). |

### Input limits

| Variable | Default | Meaning |
| --- | --- | --- |
| `ACS_MAX_TEXT` | `60000` | Max description characters per request. |
| `ACS_MAX_DESC` | `120000` | Max description characters sent upstream. |
| `ACS_MAX_BUILDING` | `900000` | Max model size accepted by `/v1/edit`. |
| `ACS_MAX_UPLOAD_MB` | `12` | Max upload size in MB. |
| `ACS_UPLOAD_MAX_IMAGE_BYTES` | `5242880` | Max bytes per image. |
| `ACS_UPLOAD_MAX_IMAGE_PIXELS` | `40000000` | Max decoded pixels per image (decompression-bomb guard). |
| `ACS_UPLOAD_MAX_IMAGE_SIDE` | `12000` | Max pixels on either image side. |
| `ACS_UPLOAD_MAX_IMAGES` | `6` | Max images per request. |
| `ACS_UPLOAD_MAX_PDF_BYTES` | `12582912` | Max PDF bytes. |
| `ACS_UPLOAD_MAX_PDF_PAGES` | `200` | Max PDF pages. |
| `ACS_UPLOAD_MAX_PDF_TEXT_CHARS` | `400000` | Max characters extracted from a PDF. |
| `ACS_UPLOAD_MAX_JSON_BYTES` | `900000` | Max uploaded JSON bytes. |
| `ACS_UPLOAD_MAX_JSON_DEPTH` | `40` | Max JSON nesting depth. |
| `ACS_UPLOAD_MAX_JSON_KEYS` | `100000` | Max JSON keys. |
| `ACS_UPLOAD_MAX_DXF_BYTES` | `16777216` | Max DXF bytes. |

### Generation budget and strategy

| Variable | Default | Meaning |
| --- | --- | --- |
| `ACS_LLM_MAX_OUTPUT_TOKENS` | `32000` | The single output-token budget; every stage ceiling derives from it. |
| `ACS_MAX_TOKENS` | *(unset)* | Legacy alias for the above, read once then ignored. |
| `ACS_MAX_TOKENS_PLAN` | *(unset → 0.50 × budget)* | Legacy explicit override for the plan stage. |
| `ACS_MAX_TOKENS_DETAIL` | *(unset → 0.75 × budget)* | Legacy explicit override for the detail stage. |
| `ACS_MAX_TOKENS_REPAIR` | *(unset → 1.00 × budget; `.env.example` suggests `48000`)* | Legacy explicit override for the repair round. Free-text edits (`acs_understand.apply_notes`) and their booking in the spend ledger use `48000` when it is unset. |
| `ACS_MAX_ESCALATIONS` | `1` | Strategy changes allowed after a truncation. |
| `ACS_MAX_GROUP_SPLITS` | `2` | Group splits allowed after a truncation. |
| `ACS_DEEP` | `auto` | Two-stage generation mode. |
| `ACS_GROUP_SIZE` | `5` | Rooms per detail group. |
| `ACS_WORKERS` | `4` | Concurrent detail groups. |
| `ACS_MAX_GROUPS` | `14` | Hard cap on detail groups. |
| `ACS_REPAIR_ROUNDS` | `1` | Repair rounds after validation failure. |

### Bounded plan chunking (KI-24 · `acs_plan_chunks`)

The plan stage used to be one call that had to emit the whole building; on a
LARGE workload its output did not fit its ceiling and the request died with
`ACS_UPSTREAM_TRUNCATED`. It is now `outline → plan_chunk[0..n]`, with chunk
size derived from the budget and re-derived from measured output.

| Variable | Default | Meaning |
| --- | --- | --- |
| `ACS_MAX_TOKENS_OUTLINE` | *(unset → derived from `ACS_MAX_BUILDING_ZONES`)* | Ceiling for the outline stage. The outline is the one stage that cannot be split, so its ceiling is sized to the declared capacity rather than to a fraction of the budget. |
| `ACS_MAX_BUILDING_ZONES` | `400` | Declared capacity. Above it the outline still keeps every zone but reports `PLAN_OUTLINE_TOO_LARGE`. |
| `ACS_PLAN_BRIEF_MAX_CHARS` | `160` | Contract cap on the per-zone `brief` in a plan chunk. Unbounded prose here is what made the plan output unbounded. |
| `ACS_PLAN_CHUNK_SAFETY` | `0.60` | Fraction of a chunk's ceiling the estimate is allowed to fill. |
| `ACS_PLAN_VERBOSITY_TOLERANCE` | `3.0` | How far past the contract the model may run before a chunk is sent unprobed. Above it, a small pilot call measures the real per-zone cost first. |
| `ACS_MAX_PLAN_CHUNK_SPLITS` | `3` | Times a chunk that reached its ceiling may be halved and retried. The ceiling itself is never raised. |
| `ACS_MAX_PLAN_CHUNKS` | `24` | Hard cap on plan chunks per request. Zones beyond it are resolved deterministically and reported, never deleted. |

### Timeouts and execution

| Variable | Default | Meaning |
| --- | --- | --- |
| `ACS_REQUEST_TIMEOUT_S` | `840` | Server deadline for one request; deliberately shorter than the frontend's 900 s so the client receives a JSON 504. |
| `ACS_WORKSPACE_JOB_TIMEOUT_S` | `1800` | Deadline for one project-workspace generation job. The page polls the job, so no HTTP client waits on it; a timeout after a saved stage can be resumed from that stage. |
| `ACS_UPSTREAM_TIMEOUT_S` | `600` | Deadline for one model-provider call. |
| `ACS_UPSTREAM_BACKOFF_S` | `2` | Backoff between retries of transient upstream faults only. |
| `ACS_WORKER_THREADS` | `8` | In-process generation worker threads. |
| `ACS_JOB_CAPACITY` | `ACS_WORKER_THREADS` (8) | Concurrent generation jobs. `render.yaml` sets 3 for the starter plan's 512 MB (audit RO-09); exports may use half of them, at least one. |
| `ACS_JOB_EXECUTOR` | `process` | `process` or `thread`; only `process` makes cancellation real. |
| `ACS_JOB_START_METHOD` | `spawn` | Multiprocessing start method. |
| `ACS_JOB_ADMISSION_WAIT_S` | `0.0` | Seconds a request waits for a free job slot. |
| `ACS_JOB_TERMINATE_GRACE_S` | `3.0` | Grace period before a cancelled job is killed. |
| `PORT` | `8000` | Listen port (Render injects it). |

### Approved 3D file

| Variable | Default | Meaning |
| --- | --- | --- |
| `ACS_GLTF_LAYOUT` | `compact` | How the approved glTF is laid out in its file (`acs_compiler.GLTF_LAYOUTS`). `compact` writes what the parts repeat once and shares it; `legacy` is the layout of before 2026-12-05 (four buffer views and four accessors a part), byte for byte. The parts, their names and their numbers are the same in both. The file is compiled on request, so `legacy` is the way back with no new approval and no generation, for every approved version whose legacy file is within the 12 MiB delivery limit (a building past it was refused before this layout and is refused again under `legacy`). An unknown value means `compact` and says so on stderr. The page itself asks for `legacy` once when its viewer cannot read a compact file; the server then logs `approved_3d_legacy_layout_served`, and a compact file that fails its own read-back at export prints `[ACS] glTF compact layout not written (cause; N parts)`. |

### Logging and diagnostics

| Variable | Default | Meaning |
| --- | --- | --- |
| `ACS_ENV` | `development` | `production` tightens logging defaults. |
| `ACS_LOG_LEVEL` | `info` | One of `debug`, `info`, `warn`, `error`. |
| `ACS_LOG_STACK_TRACES` | on outside production | Whether full tracebacks are logged. |
| `ACS_RAW_DUMP` | `last_llm_response.txt` | File for the last unparseable model reply (server-side diagnostics only). |

### Build provenance (§18)

| Variable | Default | Meaning |
| --- | --- | --- |
| `ACS_BUILD_INFO_SOURCE` | `file` in Docker; otherwise `environment` | Docker reads the stamped file only; native/local deployments retain the legacy environment-first order. Unknown modes fail closed. |
| `ACS_GIT_SHA` | *(unset)* | Build-time SHA for Docker; highest runtime precedence only in `environment` mode. |
| `ACS_BUILT_AT` | *(unset)* | Legacy runtime timestamp in `environment` mode only. Ignored by Docker's `file` mode; do not set a manual build date on Render. |
| `ACS_GIT_BRANCH` | *(unset)* | Branch name injected by the deployment. |
| `ACS_VERSION` | *(unset → `1.3`)* | Stamper or legacy runtime version override; file mode uses the artifact version. |
| `ACS_BUILD_INFO_FILE` | *(unset → `<repo>/build_info.json`)* | Path to the stamped provenance file. |
| `RENDER_GIT_COMMIT`, `COMMIT_REF`, `GITHUB_SHA`, `SOURCE_VERSION` | *(platform)* | Platform aliases read for the SHA, in that order after `ACS_GIT_SHA`. |
| `BUILD_TIMESTAMP` | *(unset)* | Legacy timestamp alias, not a value Render automatically generates. Ignored in `file` mode. |
| `RENDER_GIT_BRANCH`, `BRANCH`, `HEAD` | *(platform)* | Platform aliases for the branch. |
| `SOURCE_DATE_EPOCH` | *(unset)* | Reproducible-build timestamp honoured by `tools/write_build_info.py`. |

### Test-only

`ACS_PARITY_PY`, `ACS_PARITY_AD_PY`, `ACS_PARITY_AUTHORING_PY`,
`ACS_PARITY_BIM_PY`, `ACS_PARITY_BIM_STAGING`, `ACS_PARITY_DOCS_PY`,
`ACS_PARITY_PBR_PY`, `ACS_PARITY_RENDER_PY`, `ACS_PARITY_RUNTIME_PY`,
`ACS_PARITY_WORKSPACE_PY` (paths for the Python side of a parity comparison),
`ACS_JOB_TEST_MARKER` (cancellation-proof marker file), and
`ACS_FRONTEND_ORIGIN` (origin used by `tests/deploy/verify_backend_live.py`,
default `https://acscube.com`). None are read by
production code paths.

---

## 14. Running tests

`.github/workflows/ci.yml` is the authority: it names every suite a pull request
must pass, and `tests/remediation/test_audit_every_test_runs.py` fails when a test
file runs nowhere. `CLAUDE.md` has the exact commands for a Python, a Node and a
browser suite. In short:

```sh
ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_build_metadata.py
node tests/remediation/test_module_graph.js
sh tests/deploy/verify_deploy.sh            # deployment content; also regenerates the browser mirrors
python3 tests/security/test_security.py     # backend and configuration security
python3 tools/dependency_audit.py           # offline dependency audit
```

Exit `0` is a pass and `1` a real failure. Exit `2` means **NOT VERIFIED —
EXTERNAL ENVIRONMENT REQUIRED**: it is printed as such and is never a pass.

---

## 15. Production deploy

Two independent deployments.

### Frontend — Netlify

`netlify.toml` publishes `public/` and runs `bash tools/netlify-build.sh`. The
build base is the repository root (no `base` is declared). The build script:

1. Installs the locked packages (`npm ci`, `package-lock.json`) and copies what
   the browser runs into `public/vendor`:
   - `three@0.160.0` — `build/three.module.js` plus the whole `examples/jsm`
     tree, so addon-internal imports resolve;
   - `pdfjs-dist@4.10.38` — module and worker. An older copy left by a cached
     build is deleted.
2. Verifies that every required vendored file is present and non-empty, asserts
   `REVISION = '160'` inside `three.module.js`, and fails when a file nothing
   loads (`es-module-shims`) is back.
3. Runs `tools/check_integration.py` (one viewport contract across every layer),
   `tools/check_index_guard.py` (the published page is complete and carries the
   generated blocks), and `tools/check_api_base.py` (one API base, allowed by the
   CSP).

`set -euo pipefail` means any failure fails the build, so the previous successful
deploy stays live.

**`public/vendor` is not committed** (`.gitignore`). A bare checkout served
statically therefore has no Three.js, and the page displays its 3D-engine banner
instead of a viewport. This is expected; it is not a broken build.

### Backend — Render

`render.yaml` is a Render blueprint: `New ▸ Blueprint ▸ select the repository`.

- Service `acs-engine`, `runtime: docker`, `plan: starter`, `region: oregon`
  (pinned explicitly — an implicit region changes the hostname if the service is
  recreated elsewhere).
- `healthCheckPath: /health`.
- `ANTHROPIC_API_KEY` is declared `sync: false` — entered by hand in the Render
  dashboard, never in a file.
- `OPENAI_API_KEY` and the other secrets are declared the same way. The deploy
  check fails when the code reads a secret that `render.yaml` does not declare.
- All other values (model, allowlists, rate limits, timeouts, budgets) are set in
  the blueprint so the deployment contract is readable from the file.

The `Dockerfile` is `python:3.11-slim`, installs `requirements.txt`, copies only
the modules the service needs (an explicit `COPY` list, not `COPY .`), and runs:

```
uvicorn acs_understand_api:app --host 0.0.0.0 --port ${PORT:-8000}
```

`tests/deploy/verify_deploy.py` computes the API's transitive import closure and
asserts the Dockerfile copies every module in it, and that no deployed source
imports anything from `tests/`.

The two deployments are joined on each side: the frontend's `CONFIGURED_BASE` /
CSP `connect-src` (`https://acs-engine.onrender.com`) and the backend's
`ACS_ALLOWED_ORIGINS` / `_DEFAULT_ORIGINS`, the site's official addresses:

- `https://acscube.com`, the owner's domain and the site's primary address
  (`_DEFAULT_ORIGIN`, and Netlify's primary domain);
- `https://www.acscube.com`, which Netlify redirects to the primary address;
- `https://sprightly-selkie-d906c3.netlify.app`, the Netlify address.
- `https://naifmusfer.com` and `https://www.naifmusfer.com` as legacy origins during migration
  after [domain and sign-in setup](docs/integrations/google-signin.md).

The frontend names the primary address in `OFFICIAL_ORIGIN` and the others in
`OTHER_OFFICIAL_ORIGINS` (`public/app/boot/api-base.js`).
Google and email links return to the official address the
sign-in began on; any other request gets `ACS_AUTH_SITE_URL` (default
`https://acscube.com/`). A Netlify deploy preview or branch deploy
(`*--sprightly-selkie-d906c3.netlify.app`) is a different origin, and the
backend's CORS refuses it. On such a copy the sign-in screen shows a short
notice, and Google, email sign-in and sign-up open the sign-in on the primary
address instead of calling the backend. Guest mode works there unchanged.

### Database — Supabase migrations

`supabase/migrations/` holds the schema, its policies and functions. CI applies
every file, in file-name order, to a disposable local PostgreSQL only, on every
pull request and every push to main: the «Database schema on real PostgreSQL»
job in `.github/workflows/ci.yml` runs every `test_*_postgres.py` suite, and the
CI required check waits for it. No workflow migrates
production; each migration is applied there separately, by hand.

Production's migration history (`supabase_migrations.schema_migrations`) records
each migration under the version stamped when it was applied there, not under
the timestamp prefix of its file here. The names are the same and the schema
matches (review 16, 2026-12-07: no drift), but most versions differ:
`20260912_acs_plan_store_v2.sql` is recorded as `20261126101937`, and a few were
applied in a different order than their files sort. Therefore:

- To tell whether a migration is applied, look for its **name** (the file name
  after the prefix) in that history. A version missing from the history does
  not mean the migration is missing.
- Never re-apply a migration because its stamp is not there, and do not rewrite
  the history's versions to match these files.
- A new migration still takes a prefix later than the newest file here;
  production records it under its own apply time.

---

## 16. Security model

### CORS allowlist

`acs_understand_api.py` uses `_DEFAULT_ORIGINS` when `ACS_ALLOWED_ORIGINS` is
unset. The same list appears in `.env.example`. A configured list replaces
the defaults for both CORS and sign-in. An empty list allows only the primary
address. `tests/security/test_security.py` check S1 asserts that `allow_origins`
contains no `"*"`.

### Content Security Policy

`netlify.toml` declares it for `/*`, with the reason for each source beside it.
It allows scripts and styles from this site only: no `'unsafe-inline'` and no
`'unsafe-eval'` (KI-11). The one inline element, the import map, is allowed by
its hash. `connect-src` names the backend; `tools/check_api_base.py` fails the
build when it and the page's API origin differ. The other headers in the same
block (`X-Frame-Options`, `Cross-Origin-Opener-Policy`, `Permissions-Policy` and
the rest) are read there too.

### Search-engine exposure

The visitor pages are public since the launch (owner's decision, 2026-12-12). A
search engine carries no session, so it sees what a visitor without an account
sees; a project's data is sent only to its owner, by the server, after sign-in.

- `public/robots.txt` — `Allow: /` for every crawler, and the `Sitemap:` line. It
  names no private page.
- `public/sitemap.xml` — the pages offered to search: `/`, `/install/`,
  `/pricing.html`, `/help.html`, `/terms.html` and `/privacy.html`.
- `netlify.toml` — the `X-Robots-Tag` header, which closes the owner's page
  (`public/admin/`) to search. The header is what keeps a page out of results;
  `robots.txt` only asks a crawler not to fetch.

### Rate limiting — `acs_rate_limit.py`

One contract across every server replica, not a per-process window. Two backends
(in-memory and Redis) behind the same interface. The fail policy defaults to
`closed`: if the backend is unavailable, requests are rejected rather than waved
through. Requesting the Redis backend without a URL, or without the `redis`
package installed, raises `RateLimitBackendUnavailable` — there is no silent
fallback to memory. The memory backend is bounded by `ACS_RL_MAX_KEYS` (20000)
with least-recently-touched eviction, so forged identities cannot grow it without
limit. Client-IP derivation honours `ACS_TRUSTED_PROXIES` and ignores
`X-Real-IP` unless explicitly trusted. `health_status()` never returns
`ACS_REDIS_URL`, a host or a password.

Every numeric read goes through `env_int`, which returns the default for `""`,
`"abc"` or `None`. This is the fix for a real boot crash:
`int(os.environ.get("ACS_TRUSTED_PROXIES", "1"))` raised `ValueError` when
`.env.example` set the variable to an empty string.

### Upload validation — `acs_upload_security.py`

A pure, framework-free gate in front of the two upload routes. It validates
images (byte size, decoded pixel budget, side length, count), PDFs (bytes, pages,
extracted characters), JSON (bytes, nesting depth, key count) and DXF (bytes)
against the `ACS_UPLOAD_MAX_*` limits in §13. Rejections are mapped to the
standard error envelope as 4xx — never a 500 — and never echo a raw filename.

### Structured logging — `acs_logging.py`

JSON logs with redaction applied by field name *before* any serialisation.
`FORBIDDEN_FIELDS` is never logged and includes credentials
(`api_key`, `anthropic_api_key`, `authorization`, `token`, `secret`, `password`,
`cookie`) and user content (`text`, `description`, `prompt`, `notes`, `body`,
`building`, `model_json`, `image`, `image_bytes`, `pdf`, `pdf_bytes`, `content`,
`completion`, `response_text`, `raw`). Full tracebacks are development-only
unless `ACS_LOG_STACK_TRACES` is set explicitly.

### Engineering-authority boundary — `acs_engineering_changes.json`

The security-relevant part of §7, restated: the registry declares
`single_mutation_path` as `commit_transaction` and states
`engineering_authority=false` for the system. Every rule requires provenance;
every `ENGINEERING_PROPOSAL` requires explicit user confirmation; no
`SAFE_NORMALIZATION` may be promoted into a proposal object, and an unregistered
change id raises rather than passing silently. `health_status()` reports
`auto_commit_path: false` and `default_authority: "PROPOSE"`.

### Secrets

`ANTHROPIC_API_KEY` is entered only in the Render dashboard (`sync: false`),
never written to a file in the repository, never logged, and never returned by
any endpoint — `/health` reports presence as a boolean. `/version` and `/health`
contain no reference to `ANTHROPIC_API_KEY` or `ACS_REDIS_URL`; this is asserted
statically by `tests/remediation/test_build_metadata.py`. `.gitignore` excludes
`.env` and `.env.*` while allowing `.env.example`.

### Authentication and authorization

Sign-in is real. The login card signs in through Supabase Auth (Google, email
sign-in and sign-up); guest mode stays local to the browser. On the backend,
`acs_auth.py` admits the cost-bearing routes (`/v1/understand`, `/v1/edit`,
`/v1/understand/image`, `/v1/understand/pdf`) only with a verified access token
and fails closed: production may not run with authentication off, and
`render.yaml` sets `ACS_AUTH_MODE=oidc` with `ACS_AUTH_PROVIDER=supabase`, which
verifies the token against the project's `/auth/v1/user`. Authorization lives in
the database: every ACS table created by `supabase/migrations/` has row-level
security enabled, and project access goes through `acs_project_members`. The
workspace under `/v1/projects` needs the same verified token. Sign-in itself goes
through the server (`acs_auth_gateway.py`), which gives each visitor a share of
the site's allowance, so one visitor cannot use up everybody's.

---

## 17. Generated files — what may and may not be edited manually

**Do not edit by hand. Regenerate instead.**

| Artefact | Regenerate with |
| --- | --- |
| The generated blocks inside the modules of `public/app/` (delimited by `/* ===== ACS <LAYER> LAYER (generated by tools/build_*.py) ===== */`) | the script each file's header names. `sh tests/deploy/verify_deploy.sh` runs them as its step 0 (`tools/regenerate_blocks.py`) and fails when a committed file differs. |
| The blocks of the PBR and architectural bridges | their sources, `tools/_pbr_bridge_block.js` and `tools/_archdetail_bridge_block.js`; then the script. |
| `public/vendor/**` | `bash tools/netlify-build.sh` (Netlify) or `sh tools/vendor.sh` (local). Not committed. |
| `build_info.json` | `python3 tools/write_build_info.py`. Not committed (§18). |
| `requirements.txt` | Derived from `requirements.in` → `requirements.lock`. Edit `requirements.in`, regenerate the lock on a networked machine with `pip-compile --generate-hashes`, then copy the resolved pins across. `tests/remediation/test_dependency_lock.py` guards the agreement between the three files. |
| The `outputs/reference/` pictures of `tests/phase9_1` and `tests/phase9_2` | Produced by the capture scripts on each run; ignored by git. |
| `last_llm_response.txt` | Written at runtime by the server when a model reply cannot be parsed. |

**Safe to edit by hand** — everything else: the `acs_*.py` modules, the
`acs_*.json` specs (the mirrors copy them verbatim, so regenerate the mirrors
after editing), `public/index.html` and the hand-written modules of `public/app/`, `netlify.toml`,
`render.yaml`, `Dockerfile`, `.env.example`, the tests, and the Markdown
documents.

Note that the other `tests/phase*/outputs/` directories are tracked on purpose:
they are the reference artefacts regressions are compared against, and they are
deliberately excluded from the ignore rules.

---

## 18. Versioning

Three version axes, each with a single source of truth:

1. **Service version** — `acs_build_info.SERVICE_VERSION` (currently `1.3`),
   overridable by `ACS_VERSION`. Surfaced by `/`, `/health` and `/version`.
2. **Schema versions** — `acs_build_info.SCHEMA_VERSIONS`:
   `error_contract: acs-error-envelope/1.0.0`,
   `engineering_changes: acs-engineering-changes/1.0.0`,
   `api_base: acs-api-base/1.0.0`. `/version` merges in the live
   `ERROR_CONTRACT_VERSION` and `acs_engineering_authority.SCHEMA`. Individual
   layers additionally carry their own `schema` / `version` in their JSON specs.
3. **Build provenance** — `acs_build_info.build_info()`. Docker explicitly sets
   `ACS_BUILD_INFO_SOURCE=file`: SHA, timestamp, branch and version come from one
   `acs-build-info/1.0.0` artifact written during image build. Stale runtime
   `ACS_BUILT_AT`, `BUILD_TIMESTAMP`, SHA or version overrides cannot rename it.
   Missing/corrupt/wrong-schema artifacts return unknown identity and
   `provenance_verified: false`; startup time is never substituted for build time.

   Outside Docker, the default `ACS_BUILD_INFO_SOURCE=environment` preserves the
   previous source precedence:

   1. `ACS_GIT_SHA` / `ACS_BUILT_AT` / `ACS_GIT_BRANCH` (injected by the deploy);
   2. platform variables — `RENDER_GIT_COMMIT`, `COMMIT_REF`, `GITHUB_SHA`,
      `SOURCE_VERSION`; `BUILD_TIMESTAMP`; `RENDER_GIT_BRANCH`, `BRANCH`, `HEAD`;
   3. `build_info.json` (path from `ACS_BUILD_INFO_FILE`, default
      `<repo>/build_info.json`);
   4. the local git checkout (`git rev-parse HEAD`) — development only;
   5. the literal string `"unknown"`, reported as-is, with
      `provenance_verified: false`.

   `provenance_verified` requires a full hexadecimal SHA and a timezone-aware
   timestamp. This is metadata validation, not cryptographic attestation or
   independent proof of the build clock. `build_identifier()` returns a short display string,
   `"<version> · <12-char sha>"`.

Stamping provenance at build time:

```sh
python3 tools/write_build_info.py
python3 tools/write_build_info.py --built-at 2026-01-01T00:00:00Z
SOURCE_DATE_EPOCH=1700000000 python3 tools/write_build_info.py   # reproducible
```

It reads the SHA and branch from the git checkout (or from the platform variables
when present), resolves the timestamp from `--built-at`, then `SOURCE_DATE_EPOCH`,
then the current UTC time, writes `build_info.json` at the repository root and
prints the JSON. With `SOURCE_DATE_EPOCH` set the output is byte-identical
between runs — verified here. The file is git-ignored: it is derived from the
commit. Docker invokes the stamper with `--require-provenance`, which refuses
missing/invalid SHAs or timestamps before writing. The image build therefore
requires a known commit; it does not silently ship an unidentifiable artifact.

Render automatically exposes `RENDER_GIT_COMMIT` and `RENDER_GIT_BRANCH` at build
time through the public build arguments declared in the Dockerfile. No API key
or timestamp environment variable needs to be added. Other Docker builders must
pass the commit explicitly (this single-line command works in Bash and PowerShell):

```sh
docker build --build-arg ACS_GIT_SHA="$(git rev-parse HEAD)" --build-arg ACS_GIT_BRANCH="$(git branch --show-current)" -t acs-engine:local .
```

The stamp layer includes the revision build arguments, so a commit change
invalidates it even if only frontend files changed. Reusing a cached layer for
the same commit retains that layer's original timestamp; a restart or redeploy
is not a new build timestamp. `.dockerignore` excludes local stamps, Git data,
secrets and installed dependencies from the build context.

Migration: approve and deploy the new image, then verify `/version` against the
expected commit and the build artifact. Existing `ACS_BUILT_AT` or
`BUILD_TIMESTAMP` values are ignored in file mode; removing them later is cleanup,
not a prerequisite for correct output. Do not change `ACS_BUILD_INFO_SOURCE` back
to `environment` on Docker. Native deployments keep the old behavior unless
they explicitly opt into `file` with a generated artifact.

The Docker CI job injects stale timestamps on purpose and compares the running
`/version` and `/health` responses with the artifact and build-time interval.
`tests/remediation/test_image_build_metadata.py` separately runs the real writer
and reader in fresh processes without a Git checkout. Neither test spends an AI
provider call. See [Render Docker build arguments](https://render.com/docs/docker#environment-variable-translation)
and [Render's documented revision variables](https://render.com/docs/environment-variables).

Contract tests: `tests/remediation/test_build_metadata.py` exercises the whole
precedence chain, the `"unknown"` floor, the absence of secrets and absolute
paths in the response, empty-string tolerance for every variable the module
reads, and — statically, with `ast` — that `/version` and `/health` exist, that
`/health` carries a `build` key, and that neither response mentions
`ANTHROPIC_API_KEY` or `ACS_REDIS_URL`.

---

## 19. Known limitations

[`KNOWN-ISSUES.md`](KNOWN-ISSUES.md) is the one list, open and closed; a copy of
it here went out of date. Three facts that shape every answer about the product:

- **No regulatory or compliance claim is made anywhere in this system.** The
  rules engine ships without regulatory content and the occupancy
  classifications are synthetic.
- **A visitor's work stays in the browser.** Signed-in work is stored in
  Supabase behind authentication and row-level security (§16).
- **`public/vendor` is build-time only.** A bare checkout served statically shows
  the 3D-engine notice instead of a viewport.

---

## 20. Production verification procedure

The entry point is `tests/production/run_all.sh`, which drives
`tests/production/verify_live.py`, `tests/production/verify_live_browser.js` and
`tests/production/validate_evidence.py`. It measures the live deployments, so it
needs network egress. The workflows named `*published*` and `*production*` under
`.github/workflows/` run the read-only parts on a schedule or after a push.

### Targets

| Target | URL | Declared in |
| --- | --- | --- |
| Frontend | `https://acscube.com` (primary address; `https://sprightly-selkie-d906c3.netlify.app` serves the same deploy) | `netlify.toml` (publishes `public/`), `.env.example` and `render.yaml` (`ACS_ALLOWED_ORIGINS`), `acs_understand_api._DEFAULT_ORIGIN`, `OFFICIAL_ORIGIN` in `public/app/boot/api-base.js` |
| Backend | `https://acs-engine.onrender.com` | `render.yaml` (service `acs-engine`, `healthCheckPath: /health`), the CSP `connect-src` in `netlify.toml`, `CONFIGURED_BASE` in `public/app/boot/api-base.js` |

### Procedure

On a machine with network egress, with the repository checked out at the commit
you believe is deployed:

```sh
sh tests/production/run_all.sh
sh tests/production/run_all.sh https://acscube.com
```

What such a run must establish, in this order:

1. **Identity before measurement.** `GET https://acs-engine.onrender.com/version`
   and compare `git_sha` with the local `git rev-parse HEAD`. If
   `provenance_verified` is `false`, or the SHA differs, stop: everything that
   follows would be measuring an unknown build. This is exactly why `/version`
   and `tools/write_build_info.py` exist.
2. **Backend liveness and readiness.** `GET /health` (process alive,
   `api_key_configured: true`, subsystem blocks present, `build` block matching
   step 1) and `GET /ready` (key set, model within `ACS_ALLOWED_MODELS`, SDK
   importable). Liveness and readiness are separate on purpose — a live server
   that cannot generate must not read as healthy.
3. **CORS and headers.** A preflight from the site's primary address is accepted
   and an arbitrary origin is refused; the frontend response carries the CSP,
   `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`,
   `Cross-Origin-Opener-Policy` and `Permissions-Policy` from `netlify.toml`;
   `/` and `/admin` carry the `X-Robots-Tag` that `netlify.toml` gives each.
4. **Frontend integrity.** The published page is complete and carries every
   generated block (`tools/check_index_guard.py`), `public/vendor` is populated
   with every required file at the pinned versions, and `three.module.js`
   reports `REVISION = '160'`.
5. **Real pixels.**
   `node tests/deploy/verify_page_boot.js https://acscube.com/`
   — it prints BOOT and VISUAL MODEL as two separate verdicts and walks the
   A–J render-state matrix (base, PBR off/on, post-processing, arch detail,
   context) for every fixture, calling `ACS.renderDiagnostics()`,
   `ACS.verifyVisibleModel()` and the decoded-RGBA analyser after each
   transition.
6. **The live POST contract.** `python3 tests/deploy/verify_backend_live.py`
   (free, no model call) and, when spending on one generation request is acceptable,
   `python3 tests/deploy/verify_backend_live.py --generation`, which prints the
   full generation telemetry capture. The server may perform internal repair
   according to its configured policy. The requested generation must return
   HTTP 200 with `ok=true` and satisfy the model checks. A classified error
   envelope, including a rate limit or provider rejection, still fails the
   generation verification. Both semantic and architecture diagnostics must
   complete with zero reported findings; missing diagnostics or a compiler
   failure cannot pass. This is a geometry gate, not regulatory approval or
   proof that every dimension has verified provenance.
   An unavailable network remains unverified; no
   successful generation is inferred from health/readiness alone.
   Offline exit-code regression: `python3 tests/remediation/test_live_generation_verdict.py`.
7. **Rate limiting against a real backend.** With `ACS_RATE_LIMIT_BACKEND=redis`
   and a real `ACS_REDIS_URL`, confirm the per-visitor and global ceilings hold
   across more than one server replica and that the fail-closed policy rejects
   when the backend is unreachable.

Record the `/version` output alongside the results. A verification run that
cannot name the commit it measured is not a verification.

The generation API returns `model_validation` for the exact returned model.
`issues` is its finding count across the semantic and architecture scopes; it
is `null` when validation did not complete. Each scope retains its own findings,
and `known_issue_count` preserves partial results. Stale `meta.acs_issues` from
generation is retained as historical metadata and does not determine the API
verdict. The check runs inside the existing bounded CPU worker.

Uncited exit, fire-equipment, assembly, camera, aisle and electrical-height
thresholds are represented as six `review_requirements`. Their required values
remain `null` / `UNKNOWN` and their evaluation status is `NOT_EVALUATED`.
Observed counts describe point records in floor templates, not physical
quantities or adequacy. Eight legacy proposal types are blocked at creation and
approval, including previously saved proposals; explicit confirmation does not
validate an arbitrary rule. Other architectural proposals retain the existing
confirmation/revision path. See
[`docs/audits/2026-09-06-model-review-remediation.md`](docs/audits/2026-09-06-model-review-remediation.md)
for scope, regression evidence and remaining unknown-data work.

## Opening identity migration

The versioned door/window identity lifecycle and its compatibility limits are documented in [the 2026-09-06 implementation audit](docs/audits/2026-09-06-opening-identity.md). Legacy opening references are frozen in the first opening-edit revision; migrated models must retain their stored IDs. This change does not resolve unknown engineering dimensions or establish regulatory compliance.
