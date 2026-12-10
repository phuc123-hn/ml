# ml: web ML model for SOC alert prioritization

Advisory model only: it explains and prioritizes, a human decides. It never blocks (AGENTS rule 13).
Read `AGENTS.md` first, then `STATUS.md`, `DECISIONS.md`, `ML_CONTEXT.md`, `ML_MODULES.md`. Two-repo layout: `REPOS.md`.

## Layout
```
ml_service/pipeline/   M1 data pipeline (stdlib only), config, stop criteria
ml_service/tests/      tests on fake fixtures
ml_service/reports/    audit, per-module reports (counts only, no request content)
.data/                 downloaded datasets (git-ignored; never committed)
```

## Run (from the repo root)
See the `Reproduce M1` lines in `AGENTS.md` section 7, and `ml_service/pipeline/README.md`.
Before every push: `python ml_service/pipeline/repo_check.py` (must show 0 FAIL).

## Test interface (no model yet)
```
python ml_service/web/server.py            # http://127.0.0.1:8000  (status of M1 data, request inspector)
python ml_service/tests/test_web.py        # tests
```
It reads the committed report files (counts only) and shows how the pipeline sees one request. `POST /api/predict` answers 501
until a model exists (M3/M4). Optional `DEMO_ACCESS_CODE` protects `/api/*`; with `REQUIRE_ACCESS_CODE=1` the server refuses
to start without a code of 16+ characters. Render settings: `render.yaml`. Request text is never logged.

## Status
M1 data provenance and quality: REVIEW (`ml_service/reports/modules/M1_report.md`). M2 to M6: TODO. Details in `STATUS.md`.

## Data and licenses
Raw datasets are not in this repo. Sources and license status are in `ml_service/pipeline/config_m1.json`
(SR-BH 2020: CC0 reported, to confirm; HttpParams: MIT reported; CSIC 2010 and ECML/PKDD 2007: license not stated).

## Quick start (Windows)
1. Install Python 3.10 or newer.
2. Double-click ml_run.bat to open the local test UI (advisory model, it never blocks).
3. Optional: double-click ml_setup.bat to download the public datasets and rebuild the model. See ml_service/model/DATA_AND_LICENSE.md for sources and licenses.

Windows may show 'Windows protected your PC' for downloaded .bat files: choose More info, then Run anyway.

