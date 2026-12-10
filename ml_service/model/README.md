# Model harness (dev only)

Reads `train` and `val` of the M1 split. The `test` split is locked (`data.TestLocked`) until M5.
Writes counts and metrics only (no request text) to `ml_service/reports/results/` and `ml_service/reports/model_dev_report.md`.

```
pip install -r ml_service/requirements-model.txt
python ml_service/tests/test_model.py
python ml_service/model/train_eval.py --root .
```

Models: B0 majority, B2 format-only gradient boosting (shortcut baseline), B3 hashed char n-grams + logistic regression.
Outputs: `model_dev_metrics.csv` (per slice, with group-bootstrap 95% intervals), `source_probe.csv`, `model_dev_run.json`.
Changing `model_config.json` after seeing a run counts as a new run.

## v2 additions
- Extra validation slices: `normal_suspect(flag_rate)`, `normal_clean`, `val_without_suspect_normal`, `style_uncertain`, `len[a,b)|source`.
- `--drop-suspect-train` removes regex-suspect `normal` rows from TRAIN only; `--tag NAME` suffixes the output files so runs do not overwrite each other.
- The suspect regexes in `model_config.json` are heuristics, not labels.

```
python ml_service/model/train_eval.py --root .
python ml_service/model/train_eval.py --root . --drop-suspect-train --tag cleantrain
```

See DATA_AND_LICENSE.md for data sources, license status and how to rebuild the weights.

