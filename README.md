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

## Status
M1 data provenance and quality: REVIEW (`ml_service/reports/modules/M1_report.md`). M2 to M6: TODO. Details in `STATUS.md`.

## Data and licenses
Raw datasets are not in this repo. Sources and license status are in `ml_service/pipeline/config_m1.json`
(SR-BH 2020: CC0 reported, to confirm; HttpParams: MIT reported; CSIC 2010 and ECML/PKDD 2007: license not stated).
