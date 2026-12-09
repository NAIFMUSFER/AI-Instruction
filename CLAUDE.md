# ACS — notes for Claude Code

ACS (AI Construction Studio) turns a building description in Arabic into a checked
plan, a 3D model and drawings. Users and the product speak Arabic: every message a
user can see is written in plain Arabic.

## Layout

- Backend: FastAPI, the `acs_*.py` modules at the repository root.
  - `acs_understand_api.py` is the app.
  - `acs_workspace_http.py` and `acs_workspace_service.py` hold the signed-in workspace
    (projects, versions, jobs).
  - `acs_validate.py` is the canonical plan validator.
  - Deployed on Render from the `Dockerfile` and `render.yaml`.
- Frontend: static files under `public/`, deployed on Netlify.
  - `public/index.html` is the visitor page.
  - `public/app/` holds the modules (`ui/`, `core/`, `render/`, `trust/`, `generated/`).
  - `public/admin/` is the owner's page.
  - Three.js 0.160 is vendored at build time by `tools/netlify-build.sh` into
    `public/vendor/`, which is git-ignored.
- Data: Supabase (auth, projects, versions, jobs, files).
- Tools: `tools/`. Tests: `tests/`, mostly `tests/remediation/`.

## Running tests

CI is the authority: `.github/workflows/ci.yml` lists every suite it runs. A new
test file runs in CI only once it is added there.

- Python: `ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_<name>.py`
- Node, no browser: `node tests/remediation/test_<name>.mjs` (or `.js`)
- Browser suites (`.cjs`, Playwright, Chromium) need `public/vendor/`, which
  `bash tools/netlify-build.sh` fills. Run one browser suite at a time.
- `tests/<phase>/run_all.sh` runs a phase's older suites. It is not what CI runs.

Tests never make paid AI calls. Providers are faked.

## Gates that fail CI

- **Size checks.** After any change that alters the size of JavaScript under `public/`,
  regenerate the measured state and commit the result:
  `python3 tools/bundle_report.py && python3 tools/check_doc_claims.py --fix`.
- **Deploy check.** `tests/deploy/verify_deploy.sh` must pass. It requires that:
  - every runtime module is copied by the `Dockerfile`;
  - every environment variable the backend reads is declared in `render.yaml` or read
    with a default.

## Generated files

`public/app/generated/*` is written by `tools/build_*.py`. Each file's header names
its script.

- Most scripts write only between their markers.
- The module wrapper (imports and exports) belongs to `tools/frontend_split.js`.
- Change the source: the build script, its spec (`acs_*.json`), or the Python
  module it mirrors. Then rerun the script.
- Some scripts take `--check`, which CI runs.
- Do not hand-edit generated blocks. The next build overwrites them.

## Product rules (owner)

- **Clear internal dimensions by default.** A room given as 5.75 × 5.50 m means
  exactly that, between the finished inside faces of its walls.
  - Use wall centrelines only when the user asks, and label them clearly.
  - When a clear size cannot fit the building footprint, show the proposed size and
    ask the user before reducing it.
- **A negation is a requirement.** «بدون قبو» means no basement.
- **Never drop a stated requirement silently.** If it cannot be met, say so and
  name it in the user's words.
- **No invented rules.** Do not invent setbacks, regulations or dimensions the user
  or the plot rules did not give. State an assumption as an assumption.
- **Same checks for every path.** A plan gets the same validation and review
  whether it comes from the AI designer, the quick generator, an import or an
  edit.

## Never

- Commit keys, tokens or `.env` files.
- Put model names in commits, PRs or product text.
