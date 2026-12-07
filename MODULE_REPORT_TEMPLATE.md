# MODULE_REPORT_TEMPLATE.md

Copy this to `ml_service/reports/modules/Mn_report.md` and fill every section. A section may say "not applicable" with a reason. It may not be left blank.
Rules: no number without a result file; no "passed" without evidence; mark each claim **[V]** (verified by you in this session, with evidence) or **[R]** (taken from a file or earlier report, not re-checked).

---

# Report: M__ (module name), version __

| Field | Value |
|---|---|
| Date | |
| Report version | 1 (increase on each rework; keep older versions) |
| Author | the session model |
| Reviewer (from `ML_MODULES.md`) | |
| Verdict requested | `APPROVE` / `APPROVE WITH CONDITIONS` / `NEED DECISION` |
| Estimated hours (workbook) | |
| Actual effort | tool calls and files, not hours; say if unknown |

## 1. Scope

- What this module was supposed to deliver (copy the strength and the evidence list from `ML_MODULES.md`).
- What was done, in 3 to 6 lines.
- What was **not** done and why.

## 2. Entry conditions

| Condition | Met? | Evidence |
|---|---|---|
| (previous modules approved) | | |
| (decisions B11 to B15 needed by this module) | | |

## 3. Files created or changed

| Path | New / changed | Purpose |
|---|---|---|
| | | |

Originals untouched: confirm that no original dataset, manifest or existing code was modified or deleted. If anything was, list it and say why you asked first.

## 4. Acceptance checklist

| # | Criterion (from `ML_MODULES.md`, `ML_CONTEXT.md` section 9, or the AC-xx row) | Result | Evidence (path / command / output) |
|---|---|---|---|
| 1 | | PASS / FAIL / NOT VERIFIED | |
| 2 | | | |

Rule: a criterion without evidence is `NOT VERIFIED`, not `PASS`.

## 5. Results and numbers

Only numbers that come from a saved result file.

| Quantity | Value | n | Interval (method) | Result file | Which split |
|---|---|---|---|---|---|
| | | | | | |

For rates with k/n small, show k/n and the interval, not only a percentage. Say whether each number is development-only or a measurement (see `AGENTS.md` section 4 and `SKILL.md` section 6).
If this module produces no numbers, write "no numbers in this module".

## 6. Leakage checklist (`SKILL.md` section 3), filled honestly

| Item | Answer | Evidence or reason |
|---|---|---|
| Same template or family on both sides of a split? | | |
| Preprocessing fit on data that includes validation or test? | | |
| Any feature derived from the label, source, rule ID, ticket outcome or collection run? | | |
| Duplicates across splits (exact or near)? | | |
| Threshold or hyperparameters tuned on the test set? | | |
| Time ordering ignored where there is a time component? | | |
| Rules or models tuned while looking at the data used to measure them? | | |
| Suspiciously perfect metric? | | |

Any "yes" or "unknown" means the related number is not a measurement. Say which numbers are affected.

## 6b. Verification of earlier claims

List every `[R]` item from `ML_CONTEXT.md` that this module relied on, and whether you re-verified it now.

| Item | Was [R] | Now | How checked |
|---|---|---|---|
| | | | |

Also list any statement in the handoff files that turned out to be wrong, so the files can be corrected.

## 7. Limitations (next to the numbers, not only here)

- Data: size, number of real templates, who generated it, lab-only.
- Method: what the numbers cannot show.
- Things that would change the conclusion.

## 8. Deviations and open issues

| Item | Deviation or issue | Needs from reviewer |
|---|---|---|
| | | |

New decisions needed (add to `DECISIONS.md` section B): ...

## 9. Strength claim

| Question | Answer |
|---|---|
| Strength stated in `ML_MODULES.md` | |
| Evidence exists as files? | Yes / No |
| Condition for claiming it (from `ML_MODULES.md` section 1) met? | Yes / No / Partly |
| **Claimable now?** | **Yes / No** |
| Wording allowed on slides if No | e.g. "being evaluated", "planned" |
| Row to add to `CLAIMS.md` | |

Default is **No** whenever any evidence is missing.

## 10. What changes if this report is rejected

- What would have to be redone, and which later modules it affects (use the dependency chain in `ML_MODULES.md` section 2).

## 11. Next module

- Next module, entry conditions, whether they are met, and what you need from the reviewer.
- You do not start it until the reviewer writes `APPROVED Mn`.

---

## Reviewer sign-off (filled in by the human, not by the model)

| Field | Value |
|---|---|
| Verdict | APPROVED / APPROVED WITH CONDITIONS / REJECTED / NEED EVIDENCE |
| Conditions or required fixes | |
| Reviewer | |
| Date | |
