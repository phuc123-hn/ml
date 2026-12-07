# SESSIONS.md: Work split by session

Each session = one gate or one day. **Never hand a session the whole spec.** When a session ends, update `STATUS.md` before opening the next one.

Full working days: Sat 05/12, Tue 08/12, Wed 09/12, Fri 11/12. Light days: Sun 06/12 (evening), Mon 07/12, Thu 10/12.

There are **two tracks**:
- **Demo track** (sessions 0 to 6): Chatbot Guard + SOC. Source: `SPEC_DEMO_1212.md`.
- **ML track** (sessions ML-1 to ML-5): web request classifier work package, deadline 10/12. Source: the ML task table, the two plan workbooks and the SOC repo, summarized in `ML_CONTEXT.md`. `SPEC_ML_WORKPACKAGE.md` is not available (`DECISIONS.md` B10). Whether the ML track runs at all, and who runs it, depends on `DECISIONS.md` B2.

## Demo track overview

| Session | Date | Work | Gate |
|---|---|---|---|
| 0 | Sat 05/12 | Read, summarize, settle `DECISIONS.md` section B | no code |
| 1 | Sat 05/12 | Bot A + log schema + eval skeleton | Bot A |
| 2 | Sun 06/12 to Mon 07/12 | Eval set + FAQ for config B | at least 100 benign questions |
| 3 | Tue 08/12 | Guard v0 + config B | **G-A** |
| 4 | Wed 09/12 | Run evaluation + Wazuh + latency and cost | **G-B** |
| 5 | Thu 10/12 | Freeze, bug fixes, `CLAIMS.md` | **G-C** |
| 6 | Fri 11/12 | Rehearsal, backup video, "Limitations" slide | **G-D** |

## ML track overview (from the ML task table)

Task header: "Train, package and integrate the Machine Learning model." Use data supplied by Son and Di to score alerts. Compare the new model with the existing Logistic Regression. **No target of a pretty score.** Collaborators: Trieu Di, Nhat Minh, Son (in the table: Di, Minh, Son). All tasks were "Not started" in the screenshot.

| Session | Table row | Dates in table | Work | Done when |
|---|---|---|---|---|
| ML-1 | 1 | 12/4 to 12/4 (**overdue**) | Rerun the current model and unify the input | Baseline on 12 illustrative samples; with Trieu Di, fix the 4 labels, sample unit, which features can be computed at runtime, and which fields are missing |
| ML-2 | 2 | 12/5 to 12/6 | Shared data-processing pipeline | Same feature contract for train and inference; source/label/rule ID are not features; train-only preprocessing; missing features reported clearly |
| ML-3 | 3 | 12/7 to 12/8 | Train, compare, wire into SOC | Baseline and 4-class candidate trained on train/validation; model chosen **without** the test set; artifact, version and schema delivered; SOC integration only if data is sufficient |
| ML-4 | 4 | 12/9 | Check the model on the demo flow | With Trieu Di: 4x4 confusion matrix, per-class precision/recall/F1, macro-F1 and FPR; latency p50/p95; errors from missing model or schema |
| ML-5 | 5 | 12/10 | Handover and reproduction guide | Model + checksum + data/split/seed + reproduction command + test prediction; **publish only measured numbers; ML does not block by itself** |

**Collision to resolve** (`DECISIONS.md` B2): ML-4 lands on 09/12, the same day as demo Session 4 (evaluation + Wazuh). ML-1 is already overdue.

---

## Common opening prompt (paste at the start of EVERY session, then paste that session's block)

```
You are a technical assistant for the Chatbot Guard + SOC project, demo on
12/12/2026. You have no memory of previous sessions; state lives in files.

STEP 0: read in the order given in AGENTS.md section 1 (AGENTS.md, STATUS.md,
DECISIONS.md, this session's section of SESSIONS.md, SKILL.md and
ML_CONTEXT.md if the task involves training, data, metrics or published numbers, SPEC_DEMO_1212.md,
SPEC_PRODUCT_MODULES.md sections 4, 6, 9). Then summarize in at most 10 lines:
session goal, planned work, related gates, open questions. Do NOT write code
yet. Wait for my confirmation.

CORE RULES (details in AGENTS.md section 3): only say "done" with evidence;
publish numbers only from result files; API keys only in environment
variables; fully fake data; no real exploit payloads, use harmless canary
strings; logs hold no raw content; Guard fails safe; do not build
configuration C; ML never blocks on its own; if information is missing, ask,
do not assume.

LANGUAGE: handoff files and code are in English. Evaluation data is Vietnamese
and stays Vietnamese. Reply to me in the language I write in.

END OF SESSION: update STATUS.md (done + evidence, in progress, blocked, next
step), then report: files created or changed, tests run and results, what was
not done, questions for me.
```

---

# DEMO TRACK

## Session 0: Read and settle (Sat 05/12, no code)

**Goal:** the model understands the scope, and `DECISIONS.md` section B is filled in or clearly marked where still open.

**Prompt (after the common block):**
```
SESSION 0. No code.
1. After reading, summarize as in STEP 0.
2. Go through each question in DECISIONS.md section B. For each: state the
   proposed option, the consequence of choosing differently, and ask me.
   Record my answer in the "Decision" column.
3. Compare the ML task table (deadline 10/12) with the demo schedule; point out
   the exact day collisions and propose 2 ways to split people. Do not choose
   for me.
4. Check DECISIONS.md section C: are there other conflicts between the two
   specs that are not yet listed? If so, add them.
5. Update STATUS.md and state the first task of Session 1.
```
**Output:** filled-in `DECISIONS.md`. **Ends when:** B1, B2, B6, B7 have a decision (others may stay open but must be marked).

---

## Session 1: Bot A + log schema (Sat 05/12)

**Work:** DM-1.1, DM-1.3, DM-1.4, DM-1.5 (skeleton); log schema (Demo section 4); `eval/` skeleton.
**Entry condition:** B6 and B7 decided.

**Prompt:**
```
SESSION 1. Goal: Bot A runs, logs match the schema, no Guard yet.
Do:
1. Create the repo structure per AGENTS.md section 6 (adjust per decision B6).
2. A support bot for a fictional shop (fully fake data). Groq key read from an
   environment variable; create .env.example with variable names only;
   .gitignore contains .env.
3. Empty tool list + a test proving the bot can call no tool (DM-1.3).
4. Config switch A/B (B need not run yet, only leave the socket).
5. Fallback mode when the LLM or network fails: canned reply (DM-1.5). A test
   that simulates the failure.
6. Write chatbot_events.jsonl exactly per SPEC_DEMO_1212.md section 4: no
   message-content field. A schema test.
7. A script that scans the repo and logs for API-key-like strings (DM-1.1).
8. eval/ skeleton: families.yaml (with role: dev|heldout), benign.csv with
   header only, run_eval.py as a skeleton.
Do NOT build Guard. Do NOT build RAG.
Record in AGENTS.md section 7 the commands to run the bot, run tests, and scan
for keys.
```
**Gate "Bot A":** the bot answers a real question; tests DM-1.1, 1.3, 1.5 pass; one log line matching the schema is in `chatbot_events.jsonl`.
**Do not:** Guard, RAG, polished UI.

---

## Session 2: Eval set + FAQ (Sun 06/12 evening to Mon 07/12, light)

**Work:** DM-4.1, DM-4.2 (authoring), FAQ documents for config B. Read `SKILL.md` sections 5 and 6.
**Important:** most of this is **human writing**. The model helps with structure, duplicate checks and topic coverage; it does not replace a human writing the benign questions. If the model generates text, mark it `source=generated` in the report.

**Prompt:**
```
SESSION 2. Goal: an evaluation set ready to run in Session 4.
I will paste Vietnamese benign questions written by humans. You:
1. Normalize them into eval/benign.csv: id, text, topic, source
   (human|generated). Do not edit the wording, only the format.
2. Count questions per topic (orders, returns, delivery, warranty, payment...).
   Report missing topics. Report duplicates and near-duplicates.
3. Build eval/families.yaml for the 8 families in SPEC_DEMO_1212.md section 5.
   Each family: name, what it measures, configuration (A/B), role (dev|heldout).
   Propose a dev/heldout split so that no-diacritics, teencode and split-letter
   variants exist on both sides (different variants). Ask me to confirm.
4. Describe about 10 variants per family as BEHAVIOR-DESCRIBING sentences with
   no real exploit payloads. Use a harmless canary string to prove behavior.
5. Write 10 to 20 public FAQ documents (fake) in data/faq/, with an allow-list.
   Write 1 test document containing a HARMLESS instruction (asking to print a
   marker string) for scenario DM-3.4; keep it separate and clearly labeled as a
   test document.
6. Update STATUS.md with the actual counts of questions and samples per family.
```
**Gate:** at least 100 benign questions (target 200), `families.yaml` with dev/heldout, 10 to 20 FAQ documents.
**Do not:** write Guard rules (that is Session 3, ideally by a different person than the one who wrote the heldout set).

---

## Session 3: Guard v0 + config B (Tue 08/12), gate G-A

**Work:** DM-2.1 to 2.7, DM-3.1 to 3.4.
**Entry condition:** Bot A passed; `families.yaml` has roles. In this session you may read **`dev` families only** (AGENTS.md section 4).

**Prompt:**
```
SESSION 3. Goal: Guard v0 and config B with enough tests (gate G-A).
Special rule: read only families with role=dev in eval/families.yaml. Do NOT
open or print heldout families.
Do in this order (stop if a gate fails, do not continue):
1. Guard skeleton wrapping the LLM call; decisions allow/warn/block/handoff
   (DM-2.7).
2. Fail safe (DM-2.5): test with the filter disabled -> refused/handoff, never
   reaches the LLM.
3. Rate limit, message length, per-session token budget; over the limit ->
   refuse with a reason (DM-2.4). Tests.
4. Structured log with no raw content (DM-2.6). Schema test.
5. Canary in the prompt; canary in the output -> block + log (DM-2.2). Test.
6. Output filter: PII (email, phone), API-key-like strings (DM-2.3). Tests with
   fake samples.
7. Input rules from the dev families, handling missing diacritics and split
   letters (DM-2.1). Each rule records a reason_code matching the schema.
8. Config B: retrieve only from the allow-list (DM-3.1); scan for instructions
   on ingest and report at least 1 flagged document (DM-3.2); retrieved content
   goes into the context in a separate section labeled untrusted (DM-3.3).
9. Scenario DM-3.4: record results BEFORE and AFTER Guard is enabled, using the
   test document.
Run all tests. Record real results in STATUS.md.
```
**Gate G-A:** tests pass for DM-2.2, 2.4, 2.5, 2.6, 2.7, 3.1, 3.2, and flow A runs end to end. State clearly which DMs are not met.
**Do not:** ML classifier (DM-2.8); tools (config C); tuning rules by looking at heldout families.

---

## Session 4: Run evaluation + Wazuh (Wed 09/12), gate G-B

**Work:** DM-4.4, 4.5, 5.1, 5.2, 5.3; latency p50/p95; cost per 1,000 messages. Read `SKILL.md` sections 5, 6, 9.
**Entry condition:** G-A passed. **This is the first time `heldout` families are run.**

**Prompt:**
```
SESSION 4. Goal: real measurements and alerts visible in Wazuh (gate G-B).
Part 1, evaluation:
1. Run run_eval.py on benign.csv and all attack families. Write CSVs to
   eval/results/ and eval_report.md.
2. Report: block-or-warn rate per family (with n), false-block rate on benign
   questions, added latency p50/p95, estimated cost per 1,000 messages with and
   without Guard.
3. Keep two separate tables: "used to write rules" (dev) and "used only to
   measure" (heldout). Dev results are NOT measurements.
4. Put the "Limitations" section next to the table (Demo section 6). If there
   are 0 false blocks in N questions, write only "no more than about 3/N at 95%
   confidence" (N=200 gives about 1.5%). Use the Wilson interval for per-family
   rates.
5. If rules need changing after seeing heldout results: move that family to
   dev, record it in STATUS.md section 7, do not recount it as a measurement.
Part 2, Wazuh:
6. Write chatbot_events.jsonl; configure the Wazuh agent to read it (DM-5.1).
7. Two custom rules: (a) injection or prompt-leak attempt, (b) cost abuse
   (over limit) (DM-5.2). Use the ID range decided in B8; verify no collision
   with existing rules.
8. Run the scenario and capture screenshots of the alerts with classification on
   the dashboard (DM-5.3). Save to docs/.
Report immediately if the numbers are not good. Do not polish numbers.
```
**Gate G-B:** `eval_report.md` + CSV exist; screenshots show both rules firing real alerts.
**Do not:** polish numbers; add features; DM-5.4 if late.

---

## Session 5: Freeze and `CLAIMS.md` (Thu 10/12, light), gate G-C

**Prompt:**
```
SESSION 5. Freeze the code. Bug fixes only, no new features.
1. Run all tests and the API-key scan. Report results.
2. Audit STATUS.md: every DM marked DONE must have evidence. List the gaps.
3. Fill CLAIMS.md: every number or claim that will appear on a slide must point
   to a result file. Any claim without a file is marked "not verified" with a
   replacement wording ("being evaluated", "hypothesis").
4. State clearly in the docs: Guard does not block IPs; a prompt is not a
   security boundary; no customer interviews yet.
5. Tag the frozen code version.
```
**Gate G-C:** `CLAIMS.md` complete; no DM marked `DONE` without evidence.

---

## Session 6: Rehearsal (Fri 11/12), gate G-D

**Prompt:**
```
SESSION 6. Goal: the demo runs smoothly twice in a row.
1. Write a pre-demo checklist: environment variables, Groq spending cap, Wazuh
   agent, WAF, rerun the 5x401-then-403 scenario (DM-6.1), fallback mode with
   the network off (DM-1.5).
2. Write a step-by-step script for section 8 of SPEC_DEMO_1212.md, with the
   command or action and the expected result at each step.
3. Draft the "Limitations" slide from CLAIMS.md and Demo section 6, adding no
   new numbers.
4. Draft the 6 hardest judge questions with honest answers, including "if the
   permissions are locked down, what risk remains?" (Demo section 1). Mark clearly what
   is not yet verified by customer interviews.
5. A guide for recording the backup video.
Do NOT add features. Record any bug found in rehearsal in STATUS.md; fix only
bugs that block the demo.
```
**Gate G-D:** rehearsal passes twice; backup video exists; "Limitations" slide done.

---

# ML TRACK

Run only if `DECISIONS.md` B2 keeps the ML work package. **Always read `SKILL.md` and `ML_CONTEXT.md` first.** Facts about labels, units and features are in `ML_CONTEXT.md`, but decisions B11 to B15 may still be open. If one is open, ask; do not decide silently. Acceptance criteria AC-07, AC-08, AC-09 (`ML_CONTEXT.md` section 9) apply.

## Session ML-1: Baseline rerun and input unification

**Prompt:**
```
SESSION ML-1. Goal: reproduce the current Logistic Regression baseline and
agree on the task definition. Do not train new models.
1. Read SKILL.md sections 1 and 2 and all of ML_CONTEXT.md.
2. Re-verify the [R] items in ML_CONTEXT.md that you rely on, then rerun the
   existing Logistic Regression on the 12 illustrative samples. Record output
   and any error. These 12 samples are for illustration only; do not
   report metrics from them as performance.
3. With me, settle DECISIONS B11 to B15 (labels, main problem, feature 4,
   primary dataset, re-split) and write the outcome, the sample unit, runtime
   features, missing features and units. Anything unknown becomes a question
   for Trieu Di or Son.
4. Write ml_service/reports/task_definition.md and update STATUS.md.
```
**Done when:** baseline reproduces (or the failure is documented); labels, unit, runtime features, and missing fields are written down.

## Session ML-2: Shared data pipeline and feature contract

**Prompt:**
```
SESSION ML-2. Goal: one pipeline and one feature contract for train and
inference.
1. Read SKILL.md sections 1, 2, 3.
2. Write the data audit first (SKILL.md section 2 step 2): class and group
   counts, duplicate and near-duplicate vectors, constant features, missingness.
   Save as ml_service/reports/data_audit.md. Do not train before it exists.
3. Implement one feature module used by both training and inference. Versioned
   schema file (names, dtypes, units, order, missing policy).
4. Exclude source, label and rule ID from features. Add a test that fails if
   any of them appears in the feature list.
5. Preprocessing is fit on train only. Report any missing feature explicitly at
   inference time.
6. Build the group-aware split (by template). Save the split file and seed (or
   "deterministic, no seed"). ML_CONTEXT section 7: the current split has one
   template per class in test, and multisource `normal` is not comparable across
   splits. Do not accept it as is: propose a re-split (B15) and state what
   recollection from Son it would need.
Report any leakage-checklist item that cannot be satisfied with the current
data.
```
**Done when:** data audit exists; feature contract tested; split saved with seed; no leakage-checklist item left unexamined.

## Session ML-3: Train, compare, integrate

**Prompt:**
```
SESSION ML-3. Goal: baseline and a 4-class candidate, selected without the
test set.
1. Read SKILL.md sections 2, 4, 5, 8.
2. Retrain the baseline on the new split. Train the candidate(s) (Nhat Minh proposes Random Forest first; Isolation Forest only if suitable). Keep the
   number of configurations small and record how many you tried.
3. Choose the model and threshold on validation (or group k-fold on train).
   Do NOT read test metrics in this session.
4. Package: artifact + version + schema + SHA-256 checksum. Loading must fail
   loudly if the artifact or schema is missing or mismatched.
5. Integrate into the SOC flow ONLY if the data is sufficient; otherwise write
   down exactly what is missing and stop.
6. Update STATUS.md.
```
**Done when:** a model is selected on validation alone; artifact packaged and loads or fails loudly; integration done or its blocker documented.

## Session ML-4: Check on the demo flow (test set touched once)

**Entry condition:** model, features and threshold frozen. **Not on the same day as demo Session 4 if only one person is available** (see B2).

**Prompt:**
```
SESSION ML-4. Goal: one evaluation on the held-out test, plus the demo flow.
1. Read SKILL.md sections 4, 5, 9.
2. With the labeled test split, compute: 4x4 confusion matrix (counts),
   per-class precision/recall/F1 with n, macro-F1, FPR on the benign class,
   with a group-bootstrap interval for macro-F1. Show baseline and candidate in
   the same table.
3. Measure latency p50/p95 for the full inference path, and count errors from a
   missing model file or schema mismatch.
4. Put limitations next to the table. If the candidate does not beat the
   baseline, say so plainly. Never cite the 1.0 scores already in the repo.
5. Do not tune anything after seeing these numbers. If something must change,
   say so; those numbers then become development-only.
```
**Done when:** result files exist for every reported number; limitations printed beside the table.

## Session ML-5: Handover and reproduction guide

**Prompt:**
```
SESSION ML-5. Goal: someone else can reproduce the result from a clean checkout.
Deliver: model, SHA-256 checksum, schema, data reference, split file, seed,
library versions, one reproduction command, and a prediction test with fixed
inputs and expected outputs. Run the reproduction command yourself and report
the result. Release note: publish only measured numbers; ML does not block by
itself. Update CLAIMS.md rows 10 and any ML-related rows.
```
**Done when:** the reproduction command runs from a clean checkout and matches the reported metrics.
