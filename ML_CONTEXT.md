# ML_CONTEXT.md: Facts about the ML work (from the SOC repo and the team plan)

Read this before any ML-track session. It replaces the missing `SPEC_ML_WORKPACKAGE.md` for facts, but **not** for decisions: the open decisions are in `DECISIONS.md` section B (B11 to B15).

Sources: `SOC-main.zip` (the repo) and the two team-plan workbooks in `SOC-main/docs/` (`Ke_hoach_phan_cong_SOC_04-10_12_2026.xlsx`, `Phan_cong_SOC_de_doc_04-10_12_2026_v2.xlsx`). Dated 06/12/2026.

Verification legend:
- **[V]** I read the file or ran a query on the repo myself.
- **[R]** Reported by a previous analysis of the repo; I did not re-check it. Treat as a lead, confirm before relying on it.

`SPEC_ML_WORKPACKAGE.md` is **not in the repo** [V] and has still not been provided.

---

## 1. Most important finding: three different ML problems, no declared "main" model

| # | Problem | Unit | Labels | Features | Where |
|---|---|---|---|---|---|
| 1 | Binary Logistic Regression scoring **Wazuh alerts** | one alert + the 60 s window before it, same (agent, source address) | 0 / 1 | 5 | `ml_service/src/features/{extractor,wazuh_features}.py`, `detect/train.py` |
| 2 | 4-class classifier on **lab requests** (`controlled-lab-v1`) | one request | `normal, sqli, xss, brute_force` | 18, computed from request content | `detect/evaluate_lab_dataset.py`, `docs/dataset_lab_manifest.json` |
| 3 | `multi-source-lab-dataset-v1` | one request | 5: `normal, sqli, xss, brute_force, idor` | telemetry (5 model features) | `attack_lab/collect_multisource_dataset.py`, `docs/dataset_multisource_manifest.json` |

[V] for the existence and shape of each. **No document says which is the main model.** The ML task table row 1 ("rerun the current model and unify the input") must settle this first. Problems 1 and 2 do not share features.

## 2. Labels

- Lab v1 has exactly 4 labels: `normal`, `sqli`, `xss`, `brute_force`, 750 each, 3,000 rows [V]. `LABELS` is hard-coded in `evaluate_lab_dataset.py` [V]. This matches the 4x4 confusion matrix in the ML task table.
- Multisource has 5 labels (adds `idor`): normal 4,000; brute_force, idor, sqli, xss 1,500 each; 10,000 rows [V].
- The current baseline is **binary** [V]. A fair comparison with a 4-class model needs the three attack classes merged into "suspicious", or a separate binary view of the 4-class model.
- **Not yet decided in writing**: the final 4 labels (team task "agree labels and split", owner Trieu Di, status "Not started"). Proposal from the prior analysis [R]: `normal, sqli, xss, brute_force`, with `idor` handled by Wazuh rule 100014 because the current features carry no resource-owner information.

## 3. Prediction unit

- Baseline: one Wazuh alert plus its 60-second window (`build_wazuh_features`) [V]. There is **no "session" unit**.
- Lab v1 and multisource: one request, each row tied to a trace ID [V]. `sequence_id` for brute force in multisource is metadata, not a feature [R].
- Two traps:
  - A single `POST /login` returning 401 looks identical to a user mistyping a password, so `brute_force` cannot be identified from one request. The v1 manifest says so: "do not infer brute force from one failure" [V].
  - Wazuh generates alerts only for attack classes: in the multisource join, `label_alert_counts` has brute_force 1,500, idor 1,500, sqli 1,250, xss 1,500 and **no normal** [V]. If the unit is the alert, the `normal` class would need benign alerts, and the dataset does not contain them. (Also 250 of 1,500 sqli observations have no alert [V].)
- Proposal from the prior analysis [R]: score **alert + 60 s window** if the goal is alert prioritization in the SOC. Not decided.

## 4. Features

### 4a. Baseline, 5 features (fixed order) [V names, R details]

| # | Name | Meaning |
|---|---|---|
| 1 | `request_rate_per_minute` | alerts in 60 s divided by 20, capped at 1.5. The name says "per minute" but the value is normalized: rename [R] |
| 2 | `failed_auth_ratio` | share of alerts in group `authentication_failed` or `result=failure` [V in code] |
| 3 | `http_5xx_ratio` | share of 5xx status |
| 4 | `ids_signature_match` | 0/1: any alert in groups `brute_force, attack, attacks, ids, suricata, sql_injection, xss, web_attack, exploit_attempt` [V] |
| 5 | `rare_endpoint_ratio` | share with status 404 or group `web_scan` [V in code] |

- **Feature 4 depends on Wazuh rule groups, and those groups are assigned by the same rules that raise the alerts.** That is indirect label leakage and conflicts with the team's own contract ("do not use label or rule_id as a leaking feature"). Keep or drop is a decision for Trieu Di and Phuc (B13). Suricata is not running, so the `ids` group has no source today [R].
- Missing values: `extract_features` raises `ValueError` when a feature is missing, not numeric, or not finite (no zero padding) [V]. `build_wazuh_features` silently defaults an empty status and skips unreadable timestamps [V in code], so missing data there is **not reported clearly**: fix per the contract ("do not invent 0").

### 4b. Lab v1, 18 features from `request_input` (lowercased) [V]

`post`, `failure` (status = 401), `length` (min(len/100, 1)), character-share features `quote, angle, equals, parentheses, dash, slash, digits`, and 8 keyword flags: `select, union, " or ", script, alert, onload, onerror, javascript`.
- No missing-value handling: a missing `request_input` raises `KeyError` [R].

### 4c. Multisource

- 5 model features: `http_method, http_status, path_family, request_length, response_length` [V names via manifest keys, R details].
- `request_length` or `response_length` = 0 is a **placeholder** when the WAF blocks before Nginx: a shortcut feature [R].
- `http_status` 403 is the WAF's own decision: a leak [R].
- Detector evidence flags (`waf_blocked, waf_rule_ids, nginx_observed, app_audit_observed, auth_failure_observed`) are **not valid features** [R]. The manifest itself says rule IDs should be excluded when evaluating an independent ML detector [V].
- Never features: `label, scenario_id, sequence_id, split, trace_id`.

## 5. What can be computed at runtime

| Feature group | At runtime? | Note |
|---|---|---|
| Baseline 5 | Yes, from Wazuh Indexer | Feature 4 leaks (see 4a) |
| 18 content features (v1) | **No, not yet** | v1 manifest: "not the current Wazuh Indexer feature schema" [V]. Needs request content or query string in the logs; what Nginx logs today is unconfirmed |
| `http_method`, `path_family` | Yes (Nginx/ModSecurity) | |
| `request_length`, `response_length` | Only when Nginx observes the request | 0 when WAF blocks |
| `http_status` | Yes | 403 = WAF decision, leak |
| `waf_*`, rule IDs, Wazuh alerts | Available, not usable | Detector outputs |
| `label, scenario_id, sequence_id, split, trace_id` | Offline only | Never in a model |

## 6. Data sources and sizes

| | v1 (`controlled-lab-v1`) | multisource |
|---|---|---|
| Collected | 04/12/2026, about 7 min [V] | 04/12/2026, about 16 min [V] |
| Rows | 3,000 [V] | 10,000 [V] |
| Per class | 750 x 4 [V] | normal 4,000; others 1,500 [V] |
| Templates per class | 6 [V by split rule "four train, one validation, one test"] | 6 [R]; IDOR has only 2 principals (alice/bob) [V in code] |
| Distinct model vectors | test: 225 vectors seen in train [V] | train/val/test unique: 13/6/6; 1,000 of 1,666 test observations share a vector with train [V] |

So "750 per class" really means **6 scripted scenarios per class**, roughly 125 requests per template (v1) or 250 (multisource) [derived]. Other limits [V in manifests]: one target, one collection run; v1 did not record the collector's source hash; SQLi/XSS are payload attempts against a static endpoint; class balance is a design choice, not real prevalence; Suricata and ZAP sources have 0 rows.

How it is made: scripts `attack_lab/collect_dataset.py` (v1) and `collect_multisource_dataset.py` run in a local Docker lab, scripted traffic, labels assigned by scenario intent and joined to Nginx logs by trace ID [V]. Owner for delivery: Son. Owner for cleaning and splitting: Trieu Di. Both tasks are "Not started" in the workbook [V].

## 7. Splits and seeds

- Both sets are split **by template, deterministically**: templates 0 to 3 to train, 4 to validation, 5 to test [V: `split_for_template`, manifest `split_method`]. v1: 2,000/500/500. Multisource: 6,668/1,666/1,666 [V].
- **No random seed exists**, because nothing is random [R]. State "deterministic, no seed" rather than inventing one.
- Consequences:
  - Each class in test has **one template** (a single SQLi payload, for example) [derived].
  - In multisource, `normal` templates 0 to 3 go to `/search` (train) and templates 4 and 5 go to `/lab/idor` (validation and test) [V in `scenario`], so the normal class is not comparable across splits and is broken as a measurement.

## 8. Existing models

- **Baseline code**: `ml_service/src/detect/train.py` (1,600 iterations, learning rate 0.12, L2 0.01, zero init), `predict.py` (`LogisticRiskModel`), `evaluate.py` [V for train.py parameters via grep: 1600, 0.12; R for the rest].
- **No model file**: `ml_service/artifacts/` is **empty** [V]. The model is retrained each time the class is created. Version string in code: `logistic-demo-1` [V].
- **Training data**: `SYNTHETIC_TRAINING_DATA`, 12 hand-written samples in the code (6 and 6) [R on the count].
- **Existing numbers**: a rerun reported accuracy = precision = recall = F1 = 1.0 on the same 12 training samples [R; I did not rerun]. This is **not evidence of detection**. Do not use it as a result.
- **Second model**: pure-Python softmax, 4 classes, in `evaluate_lab_dataset.py` (250 iterations, rate 0.4) [R]. `docs/dataset_lab_metrics.json` reports accuracy and macro-F1 = 1.0 on validation and test (125 per class), with 225 test vectors seen in train and the warning "same lab and scripted scenarios; not an independent real-world validation" [V]. Treat as a **leakage alarm** (SKILL.md section 3, last item), not a success.

## 9. Team, acceptance criteria, integration contract [V, from the workbooks]

People (workbook "Phan cong"): **Son** (Nguyen Hoang Son): MVT architecture, backend, data, integration. **Hieu** (Ngo Trong Hieu): AI memory and AI Agent. **Phuc** (full name still to add): ML pipeline and model integration. **Trieu Di** (Luong Trieu Di): data quality, ML evaluation, integration QA. **Nhat Minh** (Vo Nguyen Nhat Minh): algorithm research, challenge reviewer, final review.

ML-related acceptance criteria (sheet "Nghiem thu"; all "Not checked" as of 06/12):
- **AC-07 ML data** (owner Trieu Di, checker Nhat Minh, due 07/12): source, license, checksum, counts, labels, split groups; no overlap between sets; test not used to choose the model; no secrets.
- **AC-08 ML model** (owner Phuc, checker Nhat Minh, due 09/12): baseline and candidate on the same split; F1/recall/precision/FPR/confusion matrix and latency; no obligation to reach an unjustified pretty threshold.
- **AC-09 ML in operation** (owner Phuc, checker Trieu Di, due 09/12): unified schema for train and inference; `model_version`; model errors raise a warning and a clearly marked rule fallback; ML score never used to block.

Integration contract (sheet "Hop dong tich hop"):
- **Feature contract**: name, order, unit, type, missing value, 60-second window, how each feature is computed, version. The old 5 features are the baseline, not obliged to be dropped. Train and runtime must mean the same. External data lacking a feature: state the limit, **do not invent 0**. Owners Phuc + Trieu Di with Son; locks 06/12.
- **Model artifact** (Phuc to Son/Minh, 07 to 08/12): `model_version`, `schema_version`, `checksum`, `train_dataset_version`, `seed`, `dependencies`, `threshold`, `metrics`. Only load trusted artifacts made by the team; metrics name the evaluation set; test frozen; ML score only supports prioritization.
- **Dataset ML** (Son to Trieu Di to Phuc, 05 to 06/12): `record_id`, `group/session_id`, `timestamp`, `site_id`, `feature_schema_version`, `label`, `label_source`, `dataset_source`, `split`. Never infer attack labels from 404/401 alone; a rule may be a weak label but must be recorded as such.

Candidate algorithms (Nhat Minh, row 1 and 2): Logistic Regression, Random Forest, Isolation Forest; prefer baseline and Random Forest; Isolation Forest only if suitable; no test data for selection.

## 10. Wazuh rule IDs already used in the repo [V]

`ml_rules.xml`: 100001 to 100003. `web_target_rules.xml`: 100010 to 100013. `dataset_lab_rules.xml`: 100014, 100015. Range `100100` and up is **unused in the repo**, but the live Wazuh manager may differ: verify there (DECISIONS B8).

## 11. Corrections the prior analysis asked for in `SPEC_ML_WORKPACKAGE.md` [R]

1. FR-3.6 should say: when the model fails, SOC still shows the rule score, marked `score_source = rule_fallback`.
2. Sections 3 and 6.1 should be based on the two possible problems (alert scoring or request classification), not one.
Cannot be applied here: the file is not available to me.

## 12. Repo map for ML work

```
ml_service/src/features/extractor.py        baseline feature order and validation
ml_service/src/features/wazuh_features.py   60 s window features from Wazuh hits
ml_service/src/detect/train.py              baseline training (synthetic data)
ml_service/src/detect/predict.py            LogisticRiskModel
ml_service/src/detect/evaluate.py           baseline evaluation
ml_service/src/detect/evaluate_lab_dataset.py   4-class softmax + metrics
ml_service/artifacts/                       empty
attack_lab/collect_dataset.py               v1 collector
attack_lab/collect_multisource_dataset.py   multisource collector
docs/dataset_*_manifest.json, dataset_lab_metrics.json, *_safe_sample.jsonl
infra/wazuh/rules/*.xml                     rule IDs in use
```
