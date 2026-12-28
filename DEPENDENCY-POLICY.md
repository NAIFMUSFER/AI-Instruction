# Dependency policy

Production requirements and development tools are separate. Reviewed direct inputs
are `requirements.in` and `requirements-dev.in`. They contain explicit version pins.
The production lock is `requirements.lock`; `requirements.txt` is its byte-identical
copy because Docker copies this file alone. `requirements-dev.txt` is a separate,
hashed lock and is excluded from the production image.

The production lock was refreshed against the package index on 2026-12-23 using
uv 0.13.9. The development lock remains from 2026-09-05 using uv 0.11.33.
They include distribution SHA-256 hashes and conditional dependencies for supported
platforms, including Linux and Windows. There are no unresolved dependency names.
Actual Windows installation and execution must still be tested in Windows CI.

```bash
uv pip compile --universal --python-version 3.11 --generate-hashes --no-strip-extras requirements.in -o requirements.lock
python -c "from pathlib import Path; Path('requirements.txt').write_bytes(Path('requirements.lock').read_bytes())"
uv pip compile --universal --python-version 3.11 --generate-hashes --no-strip-extras requirements-dev.in -o requirements-dev.txt
python -m pip install --require-hashes -r requirements.txt -r requirements-dev.txt
python -m pip check
```

The Starlette, multipart and pypdf upgrades address advisories detected in the old
0.36.3 / 0.0.9 / 4.0.0 pins. FastAPI changes with Starlette so declared framework
constraints remain satisfied. The Anthropic/httpx pair and Uvicorn version are
preserved. The ASGI compatibility test reads installed package metadata and executes
`pip check` instead of permanently requiring the vulnerable FastAPI/Starlette pair.

The 2026-11-09 security refresh pins certifi 2026.10.18, Pillow 13.0.0 and pypdf
6.21.4 for the dependency-audit findings. All other locked package versions are
preserved. Pillow 13 requires Python 3.11 or newer, matching Docker and CI. Its
major-version image API changes require the upload and source-preview regressions.

On 2026-12-23 the server and designer sandbox moved to pypdf 7.4.2 for
[CVE-2026-150312](https://osv.dev/vulnerability/GHSA-vxwm-8m4v-3m2w).
Pillow 13.0.0 still has an open [ImageMath advisory](https://osv.dev/vulnerability/GHSA-rr9w-vmjp-9cg9)
(CVE-2026-137940). The upload path does not use ImageMath and restricts decoding
to the validated PNG, JPEG or WebP format. These safeguards do not fix Pillow.

**Temporary scope for CVE-2026-137940, expiring 2027-01-15 00:00 UTC.**
The server image removes the optional `PIL._imagingmath` extension and
`PIL.ImageMath` wrapper in the same layer that installs the hashed wheel.
Only after the Docker job verifies both modules are absent and a PNG upload
works as the runtime user may CI exclude this single ID from the server scan.
The direct requirement, identical lock copies, installed wheel and latest
PyPI release must all be Pillow 13.0.0. Exactly one advisory record must
match both IDs and still list no fix. Missing or conflicting evidence, an
unavailable metadata check, a newer release or expiry restores the unfiltered
scan. CI logs a warning whenever it uses the exception. Both audits still run
the npm scan when pip-audit reports a finding or cannot be installed. A
successful npm result cannot clear a Python failure.

Local pip installs and the managed designer sandbox still use the upstream
wheel. The weekly audit continues to report the full upstream findings.
When a fix ships, update both `requirements.in` and the designer's `ENV_PIP`,
regenerate both copies of the production lock, remove this exception and
rerun the full audit and upload tests.

CI must fail on dependency drift, applicable vulnerability findings, unavailable advisory
services, install/hash failures or test failures. No `continue-on-error` or shell
fallback may turn a scan failure into a success. A clean advisory scan is time-bound;
it is not proof that the application has no security defects.

Runtime browser libraries must agree between the npm lock, build scripts and imports.
Use `npm ci`; include every shipped npm package in the lock so `npm audit` covers it.
Never audit only package names while downloading untracked runtime libraries later.

Every dependency update requires API/upload regressions, provider-contract tests,
frontend build checks and real Chromium for affected browser behavior. An unavailable
browser is `BROWSER NOT VERIFIED`, and prevents closing the release gate.
