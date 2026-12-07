# ML_MODULES.md: The ML model split into modules (one strength each) and how to split the budget

Dated 06/12/2026. Scope: the **web** ML model of the SOC project (alert scoring or request classification, see `DECISIONS.md` B12). It does not cover the chatbot Guard, which stays rules-only this week.

Read with `ML_CONTEXT.md` (facts from the repo) and `SKILL.md` (practice rules).

## 0. Ground rules

1. A "strength" below is a **design goal**, not a claim. It may be said in public only after its evidence exists, and then it goes into `CLAIMS.md` with its limits.
2. Hours come from the team's own workbook (`Ke_hoach_phan_cong_SOC_04-10_12_2026.xlsx`, sheet "Ke hoach"). They are the task owner's estimates, **not timesheets**, and coordination and review time is not counted there. The per-person totals match the "Phan cong" sheet (Phuc 27 h, Trieu Di 27 h, Nhat Minh 27 h).
3. I do not know the total budget, its currency, where it comes from, or its rules. This file gives **shares and a method**, not amounts. The amounts are the team's decision (`DECISIONS.md` B17).
4. Module status on 06/12/2026: all TODO. Every team task is "Not started" in the workbook.

## 1. The six modules

Each module = one strength of the larger model, one owner, a set of workbook tasks, and an evidence requirement.

| ID | Module | Strength (goal, not yet a claim) | Workbook tasks | Hours | Owner | Reviewer |
|---|---|---|---|---|---|---|
| M1 | Data provenance and quality | Trustworthy data: known source, license, checksum, counts, labels with provenance, no overlap between splits | SOC-05, 07, 08, 31 | 18 | Trieu Di (Son collects) | Nhat Minh |
| M2 | Feature contract and shared pipeline | The same features in training and live; no leakage features; missing data reported, never filled with invented zeros | SOC-04, 09 | 10 | Phuc (with Trieu Di) | Trieu Di |
| M3 | Algorithm selection and model card | A justified, explainable choice among Logistic Regression, Random Forest and (only if suitable) Isolation Forest, with stated assumptions and limits | SOC-02, 10, 15 | 14 | Nhat Minh | Phuc |
| M4 | Training and reproducibility | Anyone can rebuild the model: artifact, checksum, version, schema, data version, one reproduction command | SOC-13, 30 | 9 | Phuc | Nhat Minh |
| M5 | Independent evaluation and error analysis | Honest numbers: frozen test used once, per-class results with intervals, error analysis | SOC-14 | 5 | Trieu Di | Nhat Minh |
| M6 | Safe SOC integration and fallback | The model only advises: `model_version` and `score_source` recorded, rule score kept as floor, clear fallback when the model fails, measured latency | SOC-18, 26 | 8 | Phuc (with Son) | Trieu Di |
| | **Total** | | 13 ML tasks + SOC-31 | **64** | | |

Tasks left out on purpose: SOC-21 (site isolation regression, 5 h) and SOC-25 (full-flow evidence, 3 h) are integration QA, not ML. SOC-27 and SOC-32 are NIST review and final rehearsal.

Check of the hours: M1 4+4+7+3 = 18; M2 4+6 = 10; M3 4+6+4 = 14; M4 6+3 = 9; M5 5; M6 4+4 = 8; total 64.

### Module details

**M1. Data provenance and quality** (acceptance: AC-07, due 07/12)
- Repo today [V]: both datasets have manifests with SHA-256 and counts. Public datasets (CIC-IDS2017, CSIC 2010) are candidates only, license not established.
- Gaps [V]: one template per class in test; multisource `normal` not comparable across splits; 1,000 of 1,666 test rows share a vector with train; label source for Wazuh-joined rows needs recording (`label_source`, weak label vs scenario label).
- Evidence required: data audit report, split file, overlap check by group and hash, counts per class and source, license note, no secrets.
- Strength may be claimed when: the audit shows no group crosses splits and every class appears in every split. Otherwise write the limits.

**M2. Feature contract and shared pipeline** (acceptance: part of AC-09)
- Repo today [V]: `extractor.py` fails on missing or non-finite values (good); `wazuh_features.py` silently defaults an empty status and skips unreadable timestamps (gap); feature 4 `ids_signature_match` leaks rule groups (decision B13).
- Evidence required: one feature module and a versioned schema; a test that fails if `label`, `source` or any rule ID appears in features; missing features reported at inference; preprocessing fit on train only.
- Strength may be claimed when: the tests above pass and the train/inference parity test passes.

**M3. Algorithm selection and model card** (supports AC-08)
- Repo today: baseline Logistic Regression exists; I found no Random Forest or Isolation Forest code in the files I read.
- Evidence required: comparison table on the frozen train/validation, reasons for the choice, model card with assumptions, split method, threshold and limits; Isolation Forest only if justified.
- Strength may be claimed when: the comparison was made on validation only and the card states the limits. A claim like "ML beats the rules" (hypothesis H1) needs M5's numbers.

**M4. Training and reproducibility** (supports AC-08, AC-09)
- Repo today [V]: `ml_service/artifacts/` is empty; the model is retrained every time the class is created.
- Evidence required: artifact with SHA-256, manifest with `model_version, schema_version, checksum, train_dataset_version, seed, dependencies, threshold, metrics`, reproduction command run from a clean checkout, prediction test. Seed: "deterministic, no seed" until a random re-split exists (`DECISIONS.md` C13).
- Strength may be claimed when: someone other than the author reproduced the metrics from a clean checkout.

**M5. Independent evaluation and error analysis** (acceptance: AC-08)
- Repo today [V]: only same-lab 1.0 numbers, which are not evidence.
- Evidence required: test set touched once after model and threshold are frozen; 4x4 (or binary) confusion matrix, per-class precision/recall/F1 with n, macro-F1, FPR, group-bootstrap intervals; error analysis of misclassified cases; limits beside the table (`SKILL.md` sections 4 and 5).
- Strength may be claimed when: the report exists as files and the group split is real. This module is the smallest in hours but every other module's credibility depends on it.

**M6. Safe SOC integration and fallback** (acceptance: AC-09, due 09/12)
- Repo today: no artifact to integrate; `score_source` handling not verified by me [R].
- Evidence required: score stored with `model_version` and `score_source`; Wazuh rule score kept as floor; missing artifact or schema mismatch produces a visible warning and a rule score marked `score_source = rule_fallback`; latency p50/p95 with hardware and batch size; a test that ML output can never trigger a block.
- Strength may be claimed when: the negative tests (missing artifact, wrong schema) were run and recorded.

## 2. Dependencies and critical path

```
M1 data -> M2 pipeline -> M4 training -> M5 evaluation -> M6 integration
              ^                ^
            M3 selection ------+
```

- M5 cannot start before the M1 split is frozen. M6 cannot start before M4 produces an artifact.
- Any change to the M1 split (decision B15) forces M2 to M5 to be redone. That is the real schedule risk, larger than any single module's hours.
- Work with fixtures first (as the workbook says: "fixture first, real data after SOC-08") so M2 and M3 are not idle.

## 3. How to split the budget

### Option A: effort share (simple, transparent)

Module share = module hours / 64.

| Module | Hours | Share |
|---|---|---|
| M1 Data provenance and quality | 18 | 28.1% |
| M2 Feature contract and shared pipeline | 10 | 15.6% |
| M3 Algorithm selection and model card | 14 | 21.9% |
| M4 Training and reproducibility | 9 | 14.1% |
| M5 Independent evaluation | 5 | 7.8% |
| M6 Safe SOC integration | 8 | 12.5% |
| Total | 64 | 100.0% |

Module budget = total ML budget x share. The total is `DECISIONS.md` B17.

### Option B: effort share plus a rework reserve (recommended if B15 is not settled)

Reason: the repo shows defects in M1 (split) and M2 (leakage feature, silent defaults). Pure effort shares under-fund the places most likely to be redone.

Rule: keep a reserve of r percent of the total (parameter, proposal 10%). Distribute the rest by effort share, and give the reserve to M1 and M2 in proportion to their hours (18 : 10). Release the reserve only when B15 or B13 is decided to need rework.

Worked example with r = 10% (percent of total ML budget):

| Module | Base (90% by effort) | Reserve | Final |
|---|---|---|---|
| M1 | 25.3 | 6.4 | **31.7** |
| M2 | 14.1 | 3.6 | **17.6** |
| M3 | 19.7 | 0 | **19.7** |
| M4 | 12.7 | 0 | **12.7** |
| M5 | 7.0 | 0 | **7.0** |
| M6 | 11.3 | 0 | **11.3** |
| Total | 90.0 | 10.0 | **100.0** |

The 10% is my proposal, not a number from the workbook. Change it.

### What the hours do not cover (budget separately)

- Non-labor costs: lab VM or server time for data collection, storage, any paid compute or LLM usage. For this tabular scale (Logistic Regression, Random Forest) training itself should need only CPU, but measure it before assuming.
- Dataset licensing: public datasets are candidates only, license unconfirmed. Do not budget for them until the license is known.
- Review and coordination time: not counted in the workbook.
- Roadmap modules (section 4): unfunded this week.

## 4. Roadmap modules (not funded, not claimed this week)

| ID | Module | Why not now |
|---|---|---|
| R1 | Drift monitoring (input distribution, alert rate per class) | Needs real traffic; lab data cannot show drift |
| R2 | Continuous retraining | Out of commitment in the plan ("P1") |
| R3 | IDOR detection with resource-owner features | Current features carry no owner; IDOR stays with Wazuh rule 100014 |
| R4 | External datasets (CIC-IDS2017, CSIC 2010) | License and redistribution rights unconfirmed |
| R5 | Isolation Forest anomaly module | Only if M3 shows it fits the data |
| R6 | Chatbot input classifier | Separate model and data; cut in the demo spec (DM-2.8) |
| R7 | Larger, independent test set (about 3,000 benign for FPR bound) | Roadmap in the product spec |

## 5. Mapping to the ML sessions (`SESSIONS.md`)

| Session | Modules advanced | Workbook tasks |
|---|---|---|
| ML-1 | M2, M1 (decisions) | SOC-04, SOC-05 |
| ML-2 | M1, M2 | SOC-08, SOC-09 |
| ML-3 | M3, M4, M6 | SOC-10, SOC-13, SOC-18 |
| ML-4 | M5, M6 | SOC-14, SOC-26 |
| ML-5 | M4 | SOC-30 |

## 6. Module status (update at the end of each ML session)

| Module | Status | Evidence | Strength claimable? |
|---|---|---|---|
| M1 | TODO | | No |
| M2 | TODO | | No |
| M3 | TODO | | No |
| M4 | TODO | | No |
| M5 | TODO | | No |
| M6 | TODO | | No |

Gate protocol: each module ends with a report (`MODULE_REPORT_TEMPLATE.md`) and a stop; the next module starts only after `APPROVED Mn` (`AGENTS.md` rule 15, first prompt in `START_PROMPT.md`).

Rule: "claimable" becomes Yes only when the evidence column points to real files and the strength condition in section 1 is met.
