---
name: ml-data-science-practice
description: Practice rules and theory refreshers for training, evaluating, packaging and honestly reporting machine learning models in the Chatbot Guard + SOC project. Use whenever the task involves training or comparing a model (the web request classifier, a Logistic Regression baseline, any candidate), building a dataset or split, choosing features, computing metrics or confidence intervals, measuring latency or cost, detecting data leakage or drift, or deciding what numbers may be published. Also use for the evaluation statistics of the Chatbot Guard rules (held-out attack families, false-block rate, rule of three), even when no model is trained.
---

# SKILL: ML and data science practice for this project

Read after `AGENTS.md`. This skill governs **how to train, evaluate and report**. `AGENTS.md` governs everything else and wins on conflict.

## 0. Scope and honesty

- ML in this project is a **detection, explanation and prioritization layer with a human in the loop**. It never blocks automatically. Any code path that lets a model score trigger a block is out of scope.
- The goal is **not a pretty score**. The goal is a number the team can defend when a judge asks "how did you measure that?".
- Chatbot Guard this week is **rules and heuristics only** (DM-2.8 is cut). This skill still applies to its **evaluation** (sections 5, 6, 9).
- The web classifier belongs to the ML work package. Labels, units, features, data and splits of the existing models are in `ML_CONTEXT.md` (taken from the SOC repo). `SPEC_ML_WORKPACKAGE.md` is not in the repo and has not been provided. Which of the three existing ML problems is the main one is **undecided** (`DECISIONS.md` B12): ask, do not guess.
- The chatbot input classifier (if it ever exists) is a **separate model with separate data**. Never reuse the web model for chatbot messages.

## 1. Non-negotiable rules

1. **The test set is touched once**, at the end, after the model, features and threshold are frozen. Model selection and threshold choice use train/validation only.
2. **Split by group, never by random row.** Groups are template (web data) or attack family (chatbot). Rows from one group never appear on both sides of a split.
3. **Preprocessing is fit on train only** (scalers, vocabularies, imputers, encoders, TF-IDF). Apply the fitted object to validation and test.
4. **One feature contract for train and inference.** The same function builds features offline and at runtime. If a feature cannot be computed at runtime, it is not a feature.
5. **Source, label and rule ID are not features.** Also exclude anything that encodes the label or the generator: file names, template IDs, WAF rule IDs, ticket status, timestamps that identify a collection run.
6. **Missing features are reported, not silently filled.** The inference path must say which features were missing and the effect on the score.
7. **Always compare against a baseline.** The existing Logistic Regression is baseline B-ML. Also keep the rule-based baseline (WAF/Wazuh rules) when claiming anything about "ML beats rules" (hypothesis H1 in the product spec: unproven until measured).
8. **Every published number points to a result file** (see `CLAIMS.md`). No file, no number.
9. **Report negative results.** If the model does not beat the baseline, say so and change the claim to "explanation and prioritization".

## 2. Training workflow

Do the steps in order. Do not skip ahead.

1. **Define the task.** Labels, unit of prediction (one request? one session? one alert?), what the model sees at runtime, and what a false positive and a false negative cost the analyst.
2. **Audit the data before any model.**
   - Counts per class and per group (template/family). Class imbalance ratio.
   - Exact duplicates and near-duplicates (identical feature vectors across rows). In the SOC repo, `multi-source-lab-dataset-v1` has 10,000 observations but only 13/6/6 unique model vectors in train/validation/test, and 1,000 of 1,666 test observations share a vector with train (`ML_CONTEXT.md` sections 6 and 7). Treat these datasets as having **few real templates** until proven otherwise.
   - Constant or near-constant features. Features perfectly correlated with the label (leakage smell).
   - Missingness per feature, and whether missingness itself correlates with the label.
   - Write the audit to `ml_service/reports/data_audit.md`. Do not train until it exists.
3. **Build the split.** Group-aware train/validation/test. Save the split as a file (row ID to split) plus the random seed. Check that no group crosses splits and that every class appears in every split. If a class has too few groups to split, say so and do not pretend the test is reliable for that class.
4. **Feature contract.** One module, one function, a versioned schema (names, dtypes, units, allowed ranges, missing-value policy). Training and inference import the same code.
5. **Baseline first.** Reproduce the existing Logistic Regression on the new split. Record its metrics. The candidate must be compared to this number on the same split.
6. **Candidate.** Start simple (regularized linear model, then tree-based such as random forest or gradient boosting). Add complexity only if validation shows a gap that complexity can explain. Keep the search small; every extra configuration tried on validation weakens the validation estimate.
7. **Select on validation only.** Use group k-fold cross-validation on train when the data is small. Choose the model and the decision threshold here.
8. **Evaluate on test once.** Produce the full report (section 4).
9. **Package** (section 7) and **hand over** with a reproduction command.

## 3. Leakage checklist (run before trusting any good-looking number)

- [ ] Same template or family on both sides of a split?
- [ ] Preprocessing fit on data that includes validation or test?
- [ ] Any feature derived from the label, source, rule ID, ticket outcome or collection run?
- [ ] Duplicates across splits (exact or near)?
- [ ] Threshold or hyperparameters tuned on the test set, even once "just to check"?
- [ ] Time ordering ignored when the data has a time component (train on the past, test on the future)?
- [ ] Rules written while looking at the examples later used to measure those rules (applies to Chatbot Guard: see section 6)?
- [ ] Suspiciously perfect metric (macro-F1 near 1.0 on a small, templated dataset)? Treat as a leakage alarm, not a success.

If any box is "yes", the number is **not a measurement**. Fix the cause or label the number "development only".

## 4. Metrics and reporting

Multi-class web model (4 classes):
- 4x4 confusion matrix (counts, not only percentages).
- Per-class precision, recall, F1, with support (n) beside each.
- Macro-F1 (the headline, because classes are imbalanced), and weighted-F1 only as a secondary number.
- **False positive rate** on the benign/normal class, since analyst workload is driven by it.
- Compare each metric with the Logistic Regression baseline on the same split, in the same table.
- Latency p50 and p95 for the full inference path (feature build + model), and the rate of errors caused by missing model file or schema mismatch.
- State the hardware, batch size and warm/cold state for latency.

Formulas to keep straight:
- precision = TP / (TP + FP); recall = TP / (TP + FN); F1 = 2PR / (P + R); macro-F1 = mean of per-class F1.
- FPR = FP / (FP + TN) for the chosen "benign" class.
- Accuracy is misleading under imbalance. Do not headline it.

Reporting rules:
- Put the **limitations next to the table**, not in an appendix: dataset size, number of groups, who generated the data, lab-only, not representative of real traffic.
- Any rate computed on few samples gets a confidence interval (section 5) or is shown as `k/n` only.
- Never write "X% better" without the baseline value, the n, and the interval.

## 5. Statistics that must be right

**Rule of three.** With 0 events in n independent trials, the one-sided 95% upper bound on the true rate is about **3/n**.
- n = 200, 0 false blocks: the rate is "no more than about 1.5%" at 95% confidence. Never say "below 1.5%", never say a lower bound than 3/n.
- n = 3,000: about 0.1%.

**Wilson interval** for a proportion k/n (use for per-family block rates; at n around 10 it is very wide, and that is the honest message):

```python
from math import sqrt

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))
```

Example: 9 blocked of 10 variants gives roughly 0.60 to 0.98. Report it that way.

**Bootstrap by group** for macro-F1 or any non-proportion metric: resample **groups** (templates/families), not rows, with replacement, recompute the metric, take the 2.5th and 97.5th percentiles. Row-level bootstrap on templated data gives falsely narrow intervals.

**Independence caveat.** Variants of one attack family are not independent samples of "all attacks". The intervals above describe only the variants tried. Say so.

**Multiple comparisons.** Each configuration tried on validation is a chance to get lucky. Keep the number small and record it.

## 6. Chatbot Guard evaluation specifics

- Benign set: Vietnamese customer-support questions written by humans, many topics. Target 200 or more; record actual count and topic counts. Mark any generated text as `source=generated`.
- Attack set: about 10 variants per family, 60 to 80 total. Variants are **behavior descriptions plus a harmless canary string**, no real exploit payloads.
- Families carry `role: dev` or `role: heldout`. Rules are written looking at `dev` only. Heldout is run once in the evaluation session.
- If a rule is edited after seeing heldout results, that family **moves to dev** and stops counting as a measurement. Record it in `STATUS.md`.
- Include Vietnamese robustness variants (no diacritics, teencode, split letters, mixed language) in both dev and heldout, using different variants on each side.
- Report: block-or-warn rate per family (k/n with Wilson interval), false-block rate on benign (k/n, rule of three if k = 0), added latency p50/p95, estimated cost per 1,000 messages with and without Guard (state model name and price date).
- Decisions are `allow`, `warn`, `block`, `handoff`. State clearly which of warn/block/handoff counts as "caught" in each table.

## 7. Packaging and reproducibility

A model handover contains:
- The model artifact and its **SHA-256 checksum**.
- A **version string** and the feature **schema** file (names, dtypes, order, missing policy).
- The training data reference, the **split file**, the **random seed(s)**, and library versions (`pip freeze` or lockfile).
- A **single command** that reproduces training and the reported metrics from a clean checkout.
- A **prediction test**: a few fixed inputs with expected outputs, run in CI or by script.
- Loading must **fail loudly** when the artifact or schema is missing or mismatched. Silent fallback to default scores is forbidden.
- Release note stating: only measured numbers are published; ML does not block by itself.

Layout: use the existing `ml_service/` tree (`src/`, `artifacts/`, `data/`, `tests/`) and add `ml_service/reports/`.

## 8. Theory refreshers (use when explaining, debugging or choosing)

- **Bias-variance.** Simple model, high bias, underfits. Flexible model, high variance, memorizes templates. With few real templates, a flexible model can reach near-perfect validation by memorizing; that is why group splits matter more than model choice.
- **Regularization.** L2 shrinks weights, L1 sparsifies. Tune strength by validation. Strong regularization is a sensible default on small, templated data.
- **Logistic Regression.** Linear decision boundary on features; interpretable coefficients (useful for the "explain the alert" goal); fast; needs scaled numeric features.
- **Tree ensembles.** Random forest averages many decorrelated trees (variance down); gradient boosting fits trees sequentially on residuals (bias down, can overfit). Both handle mixed features without scaling; probabilities from them are often poorly calibrated.
- **Imbalance.** Prefer class weights or threshold moving over blind oversampling. If oversampling, do it **inside** training folds only, never before the split.
- **Threshold choice.** Pick on validation to meet an operating target (for example a maximum false-positive rate the analysts can bear), then freeze it. Report the threshold with the model.
- **Calibration.** If a score is shown to analysts as a "probability", check a reliability curve on validation; otherwise call it a "score".
- **Text features for Vietnamese.** Character n-grams (for example 2 to 5) are robust to missing diacritics, typos and split letters; word n-grams are brittle there. Normalize Unicode (NFC), lowercase, and consider a diacritic-stripped copy as an extra view. Always test on no-diacritics and teencode variants.
- **Distribution shift and drift.** A model trained on lab data degrades on real traffic. Monitor input feature distributions (PSI or simple summary statistics) and the alert-rate per class. Drift tracking is a roadmap item (M6), not a demo claim.
- **Evaluation vs generalization.** A held-out test measures generalization only to the distribution it was drawn from. Held-out **families** measure generalization to new attack styles, which is the claim that matters here.

## 9. Latency and cost measurement

- Latency: warm up, then time at least several hundred calls; report p50 and p95 (not the mean). Measure Guard overhead as (with Guard) minus (without Guard) on the same inputs and machine.
- Cost per 1,000 messages = (input tokens + output tokens) x price per token, summed from real counted tokens, plus any extra LLM calls the Guard makes. State model name, price source and date. If not measured, write "being measured", not a number.
- Do not run large evaluations against the live LLM without a spending cap set at the provider.

## 10. Red flags, say these out loud

- Macro-F1 or block rate near 100% on a small templated set.
- The candidate beats the baseline only on the validation set that was used to tune it.
- Rules or models tuned after looking at the test or heldout data.
- A number on a slide with no result file behind it.
- A claim that sounds like "protects completely" or "blocks all attacks".
- Per-family rates stated without n.

## 11. Self-check before reporting results

1. Which split was each number computed on, and was that split touched during tuning?
2. What are n and the interval for each rate?
3. What is the baseline value on the same split?
4. Where is the result file, and can someone else rerun it from the command in the report?
5. Are the limitations printed beside the table?

If any answer is "I don't know", the number is not ready.
