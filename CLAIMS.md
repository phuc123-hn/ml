# CLAIMS.md: Every claim on a slide must point to a result file

Rule: if a claim has no evidence file, **do not say it was measured**. Use the replacement wording in the last column.
Fill in during Session 5. The rows below are the expected claims; all are without evidence as of 05/12/2026.

| # | Expected claim on a slide | Evidence file | Status | Accompanying limits | If no evidence, say |
|---|---|---|---|---|---|
| 1 | Guard blocks or warns X% in attack family Y (n samples) | `eval/results/...csv` | None yet | Small, self-written set, about 10 variants per family, wide confidence interval. Heldout families only | "Being measured" |
| 2 | False-block rate on benign questions: 0 of N, no more than about 3/N (about 1.5% for N=200) at 95% confidence | `eval/results/...csv` | None yet | Self-written benign questions, not representative of real users. Never claim lower than 3/N | "Being measured" |
| 3 | Added latency p50 / p95 | `eval/results/...csv` | None yet | Measured in the lab, one machine, low load | "Being measured" |
| 4 | Estimated cost per 1,000 messages (with / without Guard) | `eval/results/...csv` | None yet | Depends on model and current price list; record model name and date | "Being measured" |
| 5 | Canary detects prompt leakage | test + log | None yet | Detects only when the canary appears intact in the output | "Planned" |
| 6 | Guard stops when the token budget is exceeded | test + Wazuh screenshot | None yet | Budget is per session, not per user | "Planned" |
| 7 | Chatbot events appear in Wazuh with two custom rules | Wazuh screenshot + rule file | None yet | Lab, scenario tried | "Planned" |
| 8 | Indirect injection through a RAG document: record before and after Guard | scenario record | None yet | One harmless test document, not representative of real attacks | "Planned" |
| 9 | WAF blocks brute force: 5x 401 then 403; Wazuh alerts | log + rules 100012/100013 | Verified in the lab (per the product spec); rerun before the demo | Lab | |
| 10 | Web 4-class model: macro-F1, per-class P/R/F1, FPR, compared with Logistic Regression and with WAF rules | ML result files (`ml_service/reports/`) | Not past the gate | Lab data, few real templates, group-aware split; interval from group bootstrap. The 1.0 scores already in the repo are not evidence (12 training samples; same-lab, one template per class) | "Being evaluated" |
| 11 | ML latency p50/p95 on the demo flow | `ml_service/reports/...` | None yet | State hardware and warm/cold state | "Being measured" |

## Things that must NOT be said

- "Fully protects" or "blocks every attack".
- "Guard blocks IPs": Guard only outputs allow/warn/block/handoff per message.
- "A prompt is enough for security": controls live in code.
- "ML blocks attacks": ML is advisory, a human decides.
- "ML beats the WAF rules": hypothesis H1 is unproven until the comparison exists.
- Any rate computed on families that were used to write the rules.
- Any price, market or competitor figure presented as fact. All of it is **hypothesis, no customer interviews yet**.
- "Customers need X": not confirmed by interviews.
- A very high ML score on the small templated dataset presented as performance, without the group split and the limits.
- Any 1.0 accuracy or macro-F1 from `docs/dataset_lab_metrics.json` or from the baseline's 12 training samples.
