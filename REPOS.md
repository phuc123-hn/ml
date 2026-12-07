# REPOS.md: two repositories, two tracks

| Repo | Track | Holds | Must not hold |
|---|---|---|---|
| `phuc123-hn/agent` | Chatbot Guard demo: bot, Guard, RAG, eval set, Wazuh chatbot rules | `bot/`, `guard/`, `rag/`, `eval/`, `wazuh/`, `tests/`, `docs/` | datasets, ML pipeline, web-model artifacts |
| `phuc123-hn/ml` (this repo) | Web ML model for SOC alert prioritization (modules M1 to M6) | `ml_service/` (pipeline, tests, reports), ML handoff docs | chatbot code, API keys, raw datasets |

## Routing rule for any session
- Request about the chatbot, Guard, RAG, the evaluation set or Wazuh chatbot rules: work in `agent`.
- Request about the web model, datasets, features, training, metrics or modules M1 to M6: work in `ml`.
- Unclear or touching both: ask the user which repo. Never copy files between repos without telling the user.

## Separation (no merging)
- No shared code, config, thresholds, decisions or claims. Each repo keeps its own `STATUS.md`, results and `CLAIMS.md`.
- A published number must point to a result file in the repo that produced it.
- The web model is never used on chatbot messages (decisions A7, C10).
- The paths keep the prefix `ml_service/` so this work can later be merged into the SOC repo without renaming anything.
