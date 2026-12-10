# STATUS.md (ML track): web ML model

**Last updated:** 07/12/2026. Repo `phuc123-hn/ml`. The chatbot track has its own repo (`agent`); see `REPOS.md`.
Status values: `TODO`, `DOING`, `REVIEW` (report waiting for the user's verdict), `DONE` (only after `APPROVED Mn`), `CUT`, `BLOCKED`.
Rule: never mark `DONE` while the Evidence column is empty.

## 1. ML modules (details in `ML_MODULES.md`)

| Module | Status | Report path | User verdict | Evidence | Strength claimable? |
|---|---|---|---|---|---|
| M1 Data provenance and quality | REVIEW | `ml_service/reports/modules/M1_report.md` | (pending) | pipeline v3 run by the user on real files: `ml_service/reports/data_audit.md`, `ml_service/reports/results/m1_*`, `ml_service/data/processed/split_manifest.json` (files not seen by the model; numbers are [R]) | No |
| M2 Feature contract and shared pipeline | TODO | | | | No |
| M3 Algorithm selection and model card | TODO | | | | No |
| M4 Training and reproducibility | TODO | | | | No |
| M5 Independent evaluation | TODO | | | | No |
| M6 Safe SOC integration and fallback | TODO | | | | No |

Conditions carried over from `APPROVED ... WITH CONDITIONS` verdicts: (none yet; proposed conditions are in `M1_report.md` section 8)

## 2. Team acceptance criteria

| ID | Criterion (short) | Owner / checker | Due | Status | Evidence |
|---|---|---|---|---|---|
| AC-07 | ML data: source, license, checksum, counts, labels, split groups; no overlap; test not used to choose the model; no secrets | Trieu Di / Nhat Minh | 07/12 | DOING | `M1_report.md` section 4: license and PII-like tokens only partly done; `brute_force` has no data |
| AC-08 | ML model: baseline and candidate on the same split; F1, recall, precision, FPR, confusion matrix, latency | Phuc / Nhat Minh | 09/12 | TODO | |
| AC-09 | ML in operation: unified schema, `model_version`, warning with marked rule fallback, never blocks | Phuc / Trieu Di | 09/12 | TODO | |

## 3. In progress / blocked
- Waiting for the verdict on M1 (`APPROVED M1`, `APPROVED M1 WITH CONDITIONS: ...` or `REJECTED M1: ...`).
- Conflict table `m1_conflicts.csv` not yet reviewed.
- `split.csv` currently holds the `mid` run; `coarse` is recommended; re-run step 3 with the chosen level last.
- Open decisions: group level (B19), conflict policy (B20), data plan for `brute_force` and `xss` (B21), PII masking (B22), library for Random Forest (B18), B13 reframed (alert baseline cannot be computed on request data).
- Licenses to confirm on the source pages: SR-BH (Dataverse), HttpParams (LICENSE file).

- Test interface added 08/12 (`ml_service/web/`, `render.yaml`): a deployment test aid, NOT a module deliverable. It shows M1 counts and a request inspector; no model, no predictions.

## 4. Next step
After the M1 verdict: M2 (feature contract). It starts only after `APPROVED M1`.

## 5. Session log

| Session | Date | What was done | Tests run (result) | Not done |
|---|---|---|---|---|
| ML-1 (M1) | 05/12 to 07/12/2026 | Read handoff and repo; research of public sources; inventory script; M1 pipeline v1 to v3 (ingest, audit, split, repo_check, stop criteria); real-data runs by the user; M1 report v1 | 13 fake-fixture tests pass in the sandbox [V]; the user ran 8 tests (v2) on the real machine [R]; v3 tests not yet run by the user | `brute_force` data, license checks, review of conflict table, M2 to M6 |
| ML-1b | 08/12/2026 | Test interface for the ML track (stdlib server, tests, Render blueprint) | 11 web tests + 13 pipeline tests pass in the sandbox [V]; real server process exercised over HTTP in the sandbox [V]; not yet run on the user's machine or in a browser | Deployment on Render, M2 to M6 |
