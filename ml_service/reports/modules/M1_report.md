# Report: M1 (Data provenance and quality), version 1

Legend: **[V]** verified by me in this session, with evidence (here: code tests in a sandbox on FAKE fixtures only).
**[R]** taken from output the user pasted from a run on the real files. The result files named below exist on the
user's machine; I have **not** received them, so every real-data number is [R], not [V].

| Field | Value |
|---|---|
| Date | 07/12/2026 |
| Report version | 1 |
| Author | the session model |
| Reviewer (from `ML_MODULES.md`) | Nhat Minh |
| Verdict requested | `APPROVE WITH CONDITIONS` (conditions in section 8) |
| Estimated hours (workbook) | 18 (SOC-05, 07, 08, 31) |
| Actual effort | not tracked in hours. 11 files created (pipeline v3, tests, config), 13 sandbox tests, 4 real-data runs by the user |

## 1. Scope

- **Strength (goal, not yet a claim):** trustworthy data: known source, license, checksum, counts, labels with provenance, no overlap between splits.
- **Evidence required:** data audit report, split file, overlap check by group and hash, counts per class and source, license note, no secrets.
- **Done:** ingest of two public sources with SHA-256 check (SR-BH 2020, HttpParams); audit with 10 checks; deterministic group-aware split at three group levels; proposed training stop rule (`stop_criteria.json`, config only); fake-fixture tests [V].
- **Not done / why:**
  - `brute_force` has **no data** (no public request-level source; needs lab data with a time window).
  - The project lab datasets (`controlled-lab-v1`, `multi-source-lab-dataset-v1`) were not available (only 12 to 15 row samples in the repo), so they are not in the pool.
  - Conflict table (which labels collide) was produced by step 2 but I have not seen it (`m1_conflicts.csv`).
  - License pages were not re-checked on the sources (SR-BH Dataverse, HttpParams LICENSE file).

## 2. Entry conditions

| Condition | Met? | Evidence |
|---|---|---|
| B11 labels | Proceed with limits | 4 labels assumed (`normal, sqli, xss, brute_force`); the pool supports 3 |
| B12 main problem | Answered by the user: (b) per-request classification | user message 06/12 |
| B14 primary dataset | Proceed with limits | public pool (SR-BH + HttpParams) used as a stand-in; lab data pending |
| B15 re-split / re-collect | Re-collect by the user: **not yet done** | `brute_force` and extra `xss` still missing |
| B13 | Not needed by M1 (needed by M2) | see section 8 |

## 3. Files created or changed

| Path | New / changed | Purpose |
|---|---|---|
| `ml_service/pipeline/common.py` | new | hashing, decoding, skeletons (fine, mid, coarse), secret patterns |
| `ml_service/pipeline/config_m1.json` | new | sources, label mapping, thresholds (PROPOSAL, version m1-0.2) |
| `ml_service/pipeline/prepare_raw.py` | new | copy the two CSVs into `.data/clean` |
| `ml_service/pipeline/step1_ingest.py` | new | normalize sources, drop sensitive columns, verify SHA-256 |
| `ml_service/pipeline/step2_audit.py` | new | audit, writes `reports/data_audit.md` and `reports/results/m1_*.csv` |
| `ml_service/pipeline/step3_split.py` | new | group-aware split, writes `data/processed/split.csv` and `split_manifest.json` |
| `ml_service/pipeline/repo_check.py` | new | pre-push check (data files, size, key-like strings) |
| `ml_service/pipeline/stop_criteria.json` | new | proposed stop rule for M3/M4 (no training code yet) |
| `ml_service/tests/test_pipeline_m1.py` | new | 13 tests on fake fixtures |

Originals untouched: no original dataset, manifest or existing code was modified or deleted. The only change to an existing file is the two lines the user appended to `.gitignore`.

## 4. Acceptance checklist

| # | Criterion | Result | Evidence |
|---|---|---|---|
| 1 | Data audit report exists | PASS [R] | `ml_service/reports/data_audit.md` (user ran step 2; console output seen, file not seen) |
| 2 | Split file exists | PASS [R] | `ml_service/data/processed/split.csv` + `split_manifest.json`. **Currently written by the `mid` run (last run)** |
| 3 | Overlap check by group and hash | PASS [R] | step 3: 0 groups cross splits (verified on the written file); step 2 C8: 0 cross-source exact duplicates. Groups are heuristic (see 7) |
| 4 | Counts per class and source | PASS [R] | `m1_label_source.csv` (not seen); totals in section 5 from console |
| 5 | License note | PARTLY | recorded in config. SR-BH CC0: reported by a university portal, NOT confirmed on Dataverse. HttpParams MIT: seen on GitHub page, LICENSE file not in the download; its `norm` part derives from CSIC (license not stated) |
| 6 | No secrets | PARTLY | cookie, body, IPs, user agent never copied (C3 PASS [R]; test [V]). Email, IPv4 and long-token patterns remain inside `request_input` (counts in section 5); to be masked in M2 |
| 7 | Every class appears in every split | PASS for `normal`, `sqli`, `xss` [R]; **`brute_force`: no data** | step 3 output |
| 8 | Test set not used to choose a model | PASS (no model trained) | no training code exists |
| 9 | AC-07 as a whole (source, license, checksum, counts, labels, groups, no overlap, no secrets) | PARTLY | rows 3 to 7 above |

## 5. Results and numbers

All counts. Source: user console output [R]. Result files: `ml_service/reports/results/m1_ingest_summary.json`, `m1_label_source.csv`, `m1_conflicts.csv`, `m1_split_check.csv`, `data/processed/split_manifest.json`.

| Quantity | Value | n | Interval | Which split |
|---|---|---|---|---|
| SR-BH rows read / kept | 907,815 / 773,288 | | count | pool |
| SR-BH excluded: other attack class / multi-label with SQLi | 132,309 / 2,218 | | count | pool |
| HttpParams rows read / kept | 31,067 / 30,688 (379 out of scope = 290 path-traversal + 89 cmdi) | | count | pool |
| Records in pool | 803,976 | | count | pool |
| Rows per label in pool | normal 544,499; sqli 258,945; xss 532 | | count | pool |
| Groups per label: fine / mid / coarse | normal 92,105 / 18,119 / 17,276; sqli 157,064 / 53,890 / 53,702; xss 495 / 468 / 468 | | count | pool |
| Rows per coarse group (average) | normal 31.5; sqli 4.8; xss 1.14 | | derived | pool |
| Rows in label-conflict groups (excluded): fine / mid / coarse | 41,456 (5.2%) / 100,474 (12.5%) / 103,502 (12.9%) | | count | pool |
| Rows dropped by the 300-per-group cap | coarse 350,111; mid 350,023 | | count | pool |
| Rows kept, coarse | 350,363: normal 103,379 (train 73,168 / val 15,496 / test 14,715); sqli 246,452 (172,690 / 37,124 / 36,638); xss 532 (372 / 77 / 83) | | count | train/val/test |
| Groups per split, coarse (train / val / test) | normal 11,687 / 2,505 / 2,505; sqli 37,187 / 7,968 / 7,968; xss 328 / 70 / 70 | | count | train/val/test |
| Rows kept, mid | 353,479: normal 106,008; sqli 246,939; xss 532 (377 / 78 / 77) | | count | train/val/test |
| Secret/PII-like patterns in `request_input` | HttpParams: email 1,788, long token 3, IPv4 1. SR-BH: IPv4 7,638, long token 400, email 5, password-parameter 1 | | count | pool |
| Cross-source exact duplicate keys | 0 | | count | pool |
| Class imbalance in kept rows (coarse) | sqli : normal = 2.38 : 1; xss = 0.15% of rows | | derived | all |

Consistency checks I made [V by arithmetic on the pasted numbers]: kept + conflict + cap-dropped = records for both levels; per-label split rows sum to kept; HttpParams excluded = 290 + 89; HttpParams kept (30,688) = 19,304 + 10,852 + 532, which matches the Kaggle metadata (that is consistency, not an independent check).

No metrics (accuracy, F1, FPR) are produced by this module.

## 6. Leakage checklist (`SKILL.md` section 3), filled honestly

| Item | Answer | Evidence or reason |
|---|---|---|
| Same template or family on both sides of a split? | **Unknown / partly.** No group crosses (0, verified on the written file), but groups are heuristic. `xss`: 1.14 rows per coarse group, so almost every row is its own group and near-duplicates across splits are likely. `sqli`: 4.8 rows per group | step 2 and step 3 output [R] |
| Preprocessing fit on data that includes validation or test? | No (no preprocessing is fit in M1) | |
| Any feature derived from the label, source, rule ID, ticket outcome or collection run? | Not yet (no features). Risk recorded: `source` and `input_kind` exist as fields and C10 shows the input format differs by source (HttpParams 0% start with `/`, SR-BH 100%). SR-BH labels come from ModSecurity CRS rules, so they are rule-derived | step 2 C10 [R]; `config_m1.json` |
| Duplicates across splits (exact or near)? | Exact: no (group-level; cross-source 0). Near: not measured | |
| Threshold or hyperparameters tuned on the test set? | No (no model) | |
| Time ordering ignored where there is a time component? | **Yes.** SR-BH has timestamps (12-day honeypot capture); the split is by group, not by time | `ML_CONTEXT`, SR-BH description |
| Rules or models tuned while looking at the data used to measure them? | The grouping heuristic was revised (v1 to v3) after looking at group counts on the whole pool, not at any model result. No model exists | |
| Suspiciously perfect metric? | None produced | |

Any "yes" or "unknown" means the related number is not a measurement. Affected: any future per-class result on `xss` and any claim that "no near-duplicates cross splits". No metric exists yet.

## 6b. Verification of earlier claims

| Item | Was [R] | Now | How checked |
|---|---|---|---|
| SR-BH has 907,814 requests (525,195 normal) | [R] source description | **File parses to 907,815 rows**; SHA-256 matched. 1 row unexplained | user run, `m1_ingest_summary.json` |
| HttpParams 31,067 rows; train + test = full | [R] | [R] confirmed by inventory (31,068 lines incl. header) and step 1 | `inventory_files.csv`, step 1 |
| SR-BH file size about 436 MB | [R] | [R] 436,437,661 bytes | `inventory_files.csv` |
| Public datasets are candidates only, license not established (`ML_MODULES` M1) | [R] | Still true. SR-BH CC0 reported; HttpParams MIT reported; CSIC/ECML: no license file in the download | inventory (no LICENSE files) |
| `ml_service/` exists in the SOC repo (AGENTS section 6) | [V earlier] | The pipeline now lives in the `AI_SOC` repo as a partial `ml_service/` (pipeline, tests, reports only) | B16 resolved de facto |
| Lab datasets: 1,000 of 1,666 test rows share a vector with train; 13/6/6 unique vectors | [R] | **Still [R]**: full lab files not available to me | |

Statements to correct in the handoff files:
- `DECISIONS.md` B14/B16 and `AGENTS.md` section 6: the pipeline lives in `AI_SOC/ml_service/`; the SOC-repo `ml_service/` service code is not copied.
- `ML_CONTEXT.md` section 6: "multisource normal not comparable across splits" is still [R]; not re-checked.
- The SR-BH row count in any document should read 907,815 for the file with this SHA-256.

## 7. Limitations (next to the numbers, not only here)

- **Data:** public honeypot and tool-generated data, not traffic of the target site. `xss` = 532 rows from one source and one tool family; test has 83 rows in 70 groups, so any `xss` rate will have a very wide interval and still be optimistic.
- **Labels:** SR-BH labels are ModSecurity CRS labels reviewed by the authors (review not described in detail). HttpParams labels come from attack tools. Neither is hand-checked gold.
- **Selection:** 12.9% of rows (coarse level) were excluded because the same request structure appears under more than one label. Results will describe structurally unambiguous requests only, which is easier than reality.
- **Closed world:** 132,309 SR-BH rows of other attack classes were excluded. A model trained here has never seen them and will force them into one of the four classes.
- **Dropped context:** cookie, body and headers are removed on purpose, but SR-BH labels may depend on them; identical request lines labeled differently are the conflicts above.
- **Groups are heuristic** (numbers, hex, literals and identifiers masked). They reduce but do not remove near-duplicates.
- **Format shortcut:** `xss` exists only in the payload-only format; most `normal` rows are path-and-query format.
- **Time:** no temporal split.
- **Would change the conclusion:** the conflict table (which labels collide), the project lab data, an independent near-duplicate measurement.

## 8. Deviations and open issues

| Item | Deviation or issue | Needs from reviewer |
|---|---|---|
| Data source | Public pool used instead of the lab datasets | Confirm acceptable as a stand-in, or provide lab files |
| `brute_force` | No data | Decide: lab data by 08/12, or drop the label from the model and leave brute force to rule 100013 |
| `xss` | One source, 532 rows | Decide whether to collect lab `xss` from several techniques and tools |
| Group level | `coarse` recommended (more conservative; 3,028 more rows excluded than `mid`). `split.csv` currently holds the `mid` run | Choose; then re-run step 3 with the chosen level last |
| Conflicts | 579 coarse groups, 103,502 rows excluded; label pairs not seen by me | Send `m1_conflicts.csv` for review |
| PII-like tokens | Emails and IPv4 remain inside `request_input` | Approve masking in M2 |
| Licenses | SR-BH on Dataverse and HttpParams LICENSE not confirmed; `norm` of HttpParams derives from CSIC (not stated) | Confirm; screenshots into the manifest |
| Repo | Pipeline lives in `AI_SOC`, not in the SOC repo | Confirm (record in `DECISIONS.md` section D) |

Conditions proposed for `APPROVE WITH CONDITIONS` (carry into M2):
1. Reviewer reads `m1_conflicts.csv` before M3 and decides the conflict policy.
2. A group level is chosen and step 3 is re-run with it last; the manifest then names that level.
3. M2 masks email, IPv4 and long tokens before features are computed and reports the source-format shortcut (per-source metrics in M5).
4. `brute_force` data (or the decision to drop the label) before M3 starts.
5. License checks closed before any public release of artifacts.

New decisions needed (add to `DECISIONS.md` section B): B18 library for Random Forest (scikit-learn vs pure Python); B19 group level; B20 conflict policy; B21 data plan for `brute_force` and `xss`; B22 PII masking policy; B13 must be reframed: the 5-feature alert baseline cannot be computed on request-level data, so the baseline for the 4-class model needs a decision.

## 9. Strength claim

| Question | Answer |
|---|---|
| Strength stated in `ML_MODULES.md` | Trustworthy data: known source, license, checksum, counts, labels with provenance, no overlap between splits |
| Evidence exists as files? | Yes on the user's machine; I have not seen the files (numbers are [R]) |
| Condition for claiming it met? ("no group crosses splits and every class appears in every split") | **Partly:** true for `normal`, `sqli`, `xss` by a heuristic group definition; `brute_force` has no data |
| **Claimable now?** | **No** |
| Wording allowed on slides | "Data audit in progress: 3 of 4 classes have a group-aware split; `brute_force` data pending" |
| Row to add to `CLAIMS.md` | Row 10 stays "Being evaluated". Add limits: public data, `xss` from one source, 12.9% excluded as ambiguous |

## 10. What changes if this report is rejected

- A different group level or conflict policy changes `split.csv`. That forces M2 to M5 to be redone (dependency chain, `ML_MODULES.md` section 2). Rejecting the public-pool stand-in would block M2 until lab data arrives.

## 11. Next module

- **M2 Feature contract and shared pipeline.** Entry conditions: M1 approved (pending) and B13 answered (needs reframing, see section 8).
- Needed from the reviewer: verdict on M1, the group level, the conflict policy, and whether M2 starts now with the three labels that have data.
- I do not start M2 until the reviewer writes `APPROVED M1` (or `APPROVED M1 WITH CONDITIONS: ...`).

---

## Reviewer sign-off (filled in by the human, not by the model)

| Field | Value |
|---|---|
| Verdict | APPROVED / APPROVED WITH CONDITIONS / REJECTED / NEED EVIDENCE |
| Conditions or required fixes | |
| Reviewer | |
| Date | |
