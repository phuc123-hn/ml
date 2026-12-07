# DECISIONS.md: Decisions

Rule for the model: section **A** is decided, follow it. Section **B** is undecided: **ask, do not assume**. The "Proposal" column is only a suggestion for the user to accept or edit; it has no force until the "Decision" column is filled.
Section **C** lists where the two specs disagree and the proposed handling.

---

## A. Decided (from the specs)

| # | Decision | Source |
|---|---|---|
| A1 | The chatbot is a **customer-support chatbot** (confirmed 05/12/2026). M2 is the main direction. M4 Copilot is not in the chatbot demo script | Product section 2 |
| A2 | The demo covers only configuration **A** (no RAG, no tools) and **B** (RAG on public FAQ, no tools). Configuration C is roadmap | Product 6.4, Demo scope |
| A3 | Guard is a **library running inside the customer's server** (wrapping the LLM call), not a gateway holding the key | Demo section 2 |
| A4 | LLM for the demo: Groq, key in an environment variable | Demo section 2 |
| A5 | Guard outputs `allow / warn / block / handoff`. It **does not block IPs** | Demo DM-2.7, 5.5 |
| A6 | Chatbot logs hold no raw conversation content. Schema per Demo section 4. Content needed for investigation is stored locally with a retention limit, separate from logs sent to Wazuh | Demo section 4 |
| A7 | No ML classifier for the chatbot this week (DM-2.8) | Demo DM-2.8 |
| A8 | Split the evaluation set **by attack family**, not randomly by row | Demo DM-4.3 |
| A9 | Keep the WAF + Wazuh brute-force scenario (5x 401 then 403); it must be rerunnable | Demo DM-6.1 |
| A10 | Cut order when late: (1) DM-2.8, DM-3.5, DM-5.4; (2) B keeps only one scenario; (3) DM-6.2 becomes "being evaluated". Do not cut: DM-1.1, 2.2, 2.4, 2.5, 2.6, 4.3, 4.5, 5.1, 5.2, 1.5 | Demo section 7 |
| A11 | Freeze code on 10/12. Bug fixes only afterwards | Demo section 7 |
| A12 | Sample sizes: at least 200 benign questions; 60 to 80 attack samples, about 10 variants per family. With 200 questions and 0 false blocks, say only "false-block rate no more than about **1.5%** at 95% confidence". Never claim lower | Demo section 6 |
| A13 | ML is advisory (explanation and prioritization), never blocks automatically. Only measured numbers are published | Product sections 1, 9; ML task table |
| A14 | Test set is touched once; split by group (template or family); preprocessing fit on train only; source/label/rule ID are not features | `SKILL.md` |

---

## B. To settle today (05/12)

Fill the "Decision" column before handing off Session 1. For any blank row, the model must ask again rather than assume.

| # | Question | Proposal (no force yet) | Decision | Owner | Date |
|---|---|---|---|---|---|
| B1 | **Who does what?** Guard / bot + RAG / evaluation set / Wazuh wiring | Team roster (from the plan workbooks): Son (backend, data, integration), Hieu (AI memory and Agent, guardrails), Phuc (ML pipeline), Trieu Di (data quality, ML evaluation, QA), Nhat Minh (algorithm research, review). Possible fit, not decided: Hieu on Guard, Son on Wazuh wiring, Trieu Di or Nhat Minh on the evaluation set. One person should not hold both Guard rules and the measuring set. Ask whether the 5 people are all available for the chatbot demo, since the SOC plan already loads them 27 to 41 hours each | | | |
| B2 | **Is the ML work package (due 10/12) cut down to minimum MUSTs?** In the ML table, row 1 (due 4/12) is still "Not started" (overdue); row 4 (check the model on the demo flow) lands on 9/12, the same day as the evaluation run and Wazuh wiring | If the same people: cut ML to handover of model + measured numbers, and move DM-6.2 to "being evaluated" | | | |
| B3 | **Competition rules:** demo length, document requirements, scoring criteria | Need the original rules. The current script is 8 to 10 minutes | | | |
| B4 | **Can we test run at the demo venue before 12/12?** | If not: backup video and fallback mode (DM-1.5) are mandatory | | | |
| B5 | **Live demo or partly video?** | Live for Guard + Wazuh; video only as backup | | | |
| B6 | **Language and framework** for bot and Guard | Python, continuing the Flask already used in M3. Needs confirmation | | | |
| B7 | **Which Groq model**, and **has a spending cap** been set at the provider? | Set the cap before running the evaluation; record the model name in `eval_report.md` | | | |
| B8 | **Wazuh lab:** where it runs, who has access, which rule ID range for chatbot rules | IDs used in the repo: 100001 to 100003, 100010 to 100013, 100014, 100015. Proposed range `100100` and up (unused in the repo). **Verify on the live Wazuh manager before use** | | | |
| B9 | **Vietnamese benign questions:** who writes them, how many exist by Tue 08/12? Preferably not the person writing the rules | Target 200, minimum 100 by Sun 06/12 | | | |
| B10 | `SPEC_ML_WORKPACKAGE.md`: it is not in the SOC repo and has not been provided | Facts are now in `ML_CONTEXT.md`. Ask the owner for the file only if its requirements differ from the plan workbooks. The prior analysis suggests two edits to it (FR-3.6 `rule_fallback`; sections 3 and 6.1 based on two possible problems) | | | |
| B11 | **ML labels, unit, features.** Facts found in the repo: see `ML_CONTEXT.md` sections 2 to 4 | Final labels not written down anywhere (Trieu Di's task 1 is "Not started"). Proposal: `normal, sqli, xss, brute_force`; `idor` stays with Wazuh rule 100014. Confirm | | | |
| B12 | **Which ML problem is the main one?** (1) score Wazuh alerts with the 60 s window, or (2) classify requests into 4 classes. They do not share features (`ML_CONTEXT.md` section 1) | Alert + 60 s window if the goal is alert prioritization in the SOC. Needs benign alerts, which the dataset lacks | | | |
| B13 | **Keep or drop `ids_signature_match`** (baseline feature 4)? It depends on Wazuh rule groups assigned by the same rules that raise the alerts: indirect label leakage | Drop for the independent comparison, or keep and label it "rule-derived" in every report | | | |
| B14 | **Primary dataset**, and can Son export content features for the 10,000 observations? The 18 content features are not available at runtime today | Decide after B12. Without content in the logs, the 4-class content model cannot run live | | | |
| B15 | **Re-split / re-collect.** Current split has one template per class in test, and `normal` in multisource covers `/search` only in train and `/lab/idor` only in validation and test | Ask Son for more templates per class and normal coverage in all splits, or state loudly that test is one template per class and cap all claims. Time cost for Son must be weighed against the 10/12 deadline | | | |
| B17 | **ML budget:** total amount, currency, who decides, and the basis: Option A (effort share) or Option B (effort + rework reserve, parameter r) in `ML_MODULES.md` section 3. Also which non-labor costs (VM time, storage, compute) are budgeted | Option B with r = 10% while B15 is unsettled. Amounts are the team's decision; the model must not invent prices | | | |
| B16 | **Where does the chatbot demo code live**: inside the SOC repo or a new repo? | New directories in the same repo if the team shares it; otherwise a new repo. Confirm | | | |

---

## C. Conflicts between the two specs and the proposed handling

| # | Point | `SPEC_DEMO_1212` | `SPEC_PRODUCT_MODULES` | Proposed handling |
|---|---|---|---|---|
| C1 | Size of the benign set | At least 200 | About 3,000 (to reject FPR > 0.1%) | Build 200 for the demo, **state the 1.5% limit**. 3,000 goes to the roadmap |
| C2 | Level of human-written benign questions | MUST (DM-4.1) | SHOULD (PR-2.13) | Follow Demo: MUST |
| C3 | Input classifier | Rules + heuristics only; ML cut (DM-2.8) | "rules + small model" | Follow Demo: rules only. Record in the roadmap |
| C4 | Tool allow-list | Tool list empty (DM-1.3) | PR-2.4 requires an allow-list and parameter checks | Implement an **empty** allow-list, test that any tool call is rejected. Parameter checks belong to configuration C |
| C5 | Customer-data access control, money actions pending approval | Absent | PR-2.9, 2.10 (configuration C only) | Out of scope this week. Do not build, do not claim |
| C6 | Evaluation language | Vietnamese | Vietnamese and English (PR-2.6) | Vietnamese is mandatory; English only if time remains |
| C7 | PII masking in logs | Logs have no content field, so nothing to mask | PR-2.12 requires masking PII in output and logs | Output: PII filter (DM-2.3). Logs: verify no content field by scanning a log sample |
| C8 | Triage / reports (M4, M5) | Only a ticket via the existing flow (DM-5.4, SHOULD) | M4, M5 in the MVP | The demo builds nothing new for M4/M5. Use the existing flow if time allows |
| C9 | Numbers on slides | Each number points to a result file | `CLAIMS.md` | Create `CLAIMS.md` before 10/12 (template included) |
| C10 | Machine learning scope | ML is cut for the chatbot | Product M1 has an ML layer with H1 unproven | The ML track concerns the **web** model only. Chatbot Guard stays rules-only. Never reuse the web model for chatbot messages |
| C11 | Number of ML labels | Not covered | ML task table says 4 labels; product spec lists IDOR among the web threats | Repo lab v1 has 4 labels without `idor`; multisource has 5 with `idor`. Proposal: 4 labels, IDOR via rule 100014 (B11) |
| C12 | ML repo layout | Earlier handoff proposed `ml/` | Repo already has `ml_service/` | Use `ml_service/` and add `ml_service/reports/`. No parallel tree |
| C13 | Seed in the artifact manifest | Not covered | Contract requires `seed` | Current splits are deterministic with no seed in the collectors. Write "deterministic, no seed" rather than inventing one; add a seed once a random re-split exists |

---

## D. New decision log

When a decision is made during work, add a line here (date, decision, reason, owner).

| Date | Decision | Reason | Owner |
|---|---|---|---|
| | | | |
