# Model dev report (DEV ONLY, not a measurement)

Config `model-dev-0.2`; data from split config `m1-0.2`. Validation split only; the test split was NOT touched. Counts and metrics only, no request content.

## Validation metrics with 95% group-bootstrap intervals

| Slice | Metric | B0_majority | B2_style_hgb | B3_char_ngram_lr |
|---|---|---|---|---|
| cross:httpparams->sr_bh_2020 | macro_f1 | - | 0.6964 [0.6665, 0.7209] | 0.5931 [0.5694, 0.6173] |
| cross:httpparams->sr_bh_2020 | fpr_normal | - | 0.5207 [0.4759, 0.5808] | 0.0009 [0.0002, 0.0021] |
| cross:httpparams->sr_bh_2020 | recall_sqli | - | 0.8886 [0.8741, 0.9044] | 0.4248 [0.4044, 0.4443] |
| cross:sr_bh_2020->httpparams | macro_f1 | - | 0.9311 [0.621, 0.9887] | 0.9696 [0.8813, 0.9832] |
| cross:sr_bh_2020->httpparams | fpr_normal | - | 0.1718 [0.0226, 0.8227] | 0.0013 [0.0, 0.01] |
| cross:sr_bh_2020->httpparams | recall_sqli | - | 0.997 [0.9945, 0.9994] | 0.9606 [0.9467, 0.9722] |
| len[10,30)|httpparams | macro_f1 | - | 0.9985 [0.9947, 1.0] | 1.0 [1.0, 1.0] |
| len[10,30)|httpparams | fpr_normal | - | 0.0028 [0.0, 0.0157] | 0.0 [0.0, 0.0] |
| len[10,30)|httpparams | recall_sqli | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[10,30)|httpparams | recall_xss | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[10,30)|sr_bh_2020 | macro_f1 | - | 0.9963 [0.9902, 1.0] | 0.9171 [0.8486, 0.9785] |
| len[10,30)|sr_bh_2020 | fpr_normal | - | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| len[10,30)|sr_bh_2020 | recall_sqli | - | 0.9949 [0.9854, 1.0] | 0.879 [0.7613, 0.9668] |
| len[120,1000000)|sr_bh_2020 | macro_f1 | - | 0.9956 [0.9916, 0.9987] | 0.9711 [0.9607, 0.9798] |
| len[120,1000000)|sr_bh_2020 | fpr_normal | - | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| len[120,1000000)|sr_bh_2020 | recall_sqli | - | 0.9991 [0.9984, 0.9997] | 0.994 [0.992, 0.9957] |
| len[30,60)|httpparams | macro_f1 | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[30,60)|httpparams | fpr_normal | - | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| len[30,60)|httpparams | recall_sqli | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[30,60)|httpparams | recall_xss | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[30,60)|sr_bh_2020 | macro_f1 | - | 0.998 [0.9963, 0.9992] | 0.9639 [0.945, 0.975] |
| len[30,60)|sr_bh_2020 | fpr_normal | - | 0.0028 [0.0007, 0.006] | 0.0022 [0.0, 0.0058] |
| len[30,60)|sr_bh_2020 | recall_sqli | - | 0.9989 [0.9977, 0.9997] | 0.955 [0.9378, 0.97] |
| len[60,120)|sr_bh_2020 | macro_f1 | - | 0.9969 [0.9955, 0.9981] | 0.9608 [0.9524, 0.969] |
| len[60,120)|sr_bh_2020 | fpr_normal | - | 0.005 [0.002, 0.0086] | 0.0022 [0.0, 0.0053] |
| len[60,120)|sr_bh_2020 | recall_sqli | - | 0.9986 [0.9979, 0.9992] | 0.9604 [0.9527, 0.9683] |
| normal_clean | macro_f1 | - | 0.9981 [0.9967, 0.9991] | 0.9991 [0.998, 0.9999] |
| normal_clean | fpr_normal | - | 0.0037 [0.0018, 0.0066] | 0.0019 [0.0003, 0.0039] |
| normal_suspect(flag_rate) | macro_f1 | - | 0.4252 [0.3653, 0.4846] | 0.831 [0.7957, 0.8582] |
| normal_suspect(flag_rate) | fpr_normal | - | 0.73 [0.6802, 0.7766] | 0.2891 [0.2484, 0.3392] |
| source:httpparams | macro_f1 | 0.2643 [0.2084, 0.314] | 0.9974 [0.9921, 1.0] | 0.9997 [0.9979, 1.0] |
| source:httpparams | fpr_normal | 1.0 [1.0, 1.0] | 0.0013 [0.0, 0.0108] | 0.0 [0.0, 0.0] |
| source:httpparams | recall_sqli | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] | 0.9994 [0.9981, 1.0] |
| source:httpparams | recall_xss | 0.0 [0.0, 0.0] | 0.987 [0.958, 1.0] | 1.0 [1.0, 1.0] |
| source:sr_bh_2020 | macro_f1 | 0.4141 [0.4052, 0.4237] | 0.9191 [0.9088, 0.9286] | 0.9416 [0.9328, 0.9497] |
| source:sr_bh_2020 | fpr_normal | 1.0 [1.0, 1.0] | 0.2105 [0.1824, 0.2399] | 0.0837 [0.0693, 0.1003] |
| source:sr_bh_2020 | recall_sqli | 1.0 [1.0, 1.0] | 0.9986 [0.9982, 0.9992] | 0.9647 [0.9573, 0.9714] |
| style_uncertain | macro_f1 | - | 0.3674 [0.3161, 0.4252] | 0.8298 [0.7342, 0.9068] |
| style_uncertain | fpr_normal | - | 0.6648 [0.6113, 0.7129] | 0.0797 [0.036, 0.1453] |
| style_uncertain | recall_sqli | - | 0.781 [0.6788, 0.854] | 0.8476 [0.7532, 0.9135] |
| val_all | macro_f1 | 0.2755 [0.2677, 0.2819] | 0.9467 [0.937, 0.9543] | 0.7763 [0.7359, 0.8297] |
| val_all | fpr_normal | 1.0 [1.0, 1.0] | 0.1999 [0.172, 0.2289] | 0.0794 [0.0642, 0.0946] |
| val_all | recall_sqli | 1.0 [1.0, 1.0] | 0.9987 [0.9982, 0.9992] | 0.9662 [0.9597, 0.9723] |
| val_all | recall_xss | 0.0 [0.0, 0.0] | 0.987 [0.9542, 1.0] | 1.0 [1.0, 1.0] |
| val_without_suspect_normal | macro_f1 | - | 0.9961 [0.9897, 0.9986] | 0.9764 [0.9703, 0.981] |
| val_without_suspect_normal | fpr_normal | - | 0.0037 [0.0016, 0.0065] | 0.0019 [0.0003, 0.0039] |
| val_without_suspect_normal | recall_sqli | - | 0.9987 [0.9982, 0.9992] | 0.9662 [0.9592, 0.9722] |
| val_without_suspect_normal | recall_xss | - | 0.987 [0.9506, 1.0] | 1.0 [1.0, 1.0] |

## Source probe (can the source be predicted from the features, within one label?)

| Label | Sources | Features | Rows | Groups | AUC |
|---|---|---|---|---|---|
| normal | httpparams vs sr_bh_2020 | B2_style_hgb | 16442 | 4138 | 0.9999 |
| normal | httpparams vs sr_bh_2020 | B3_char_ngram_lr | 16442 | 4138 | 0.9987 |
| sqli | httpparams vs sr_bh_2020 | B2_style_hgb | 22646 | 15229 | 1.0 |
| sqli | httpparams vs sr_bh_2020 | B3_char_ngram_lr | 22646 | 15229 | 1.0 |

Permutation check (shuffled train labels, B3): macro-F1 = 0.3027 (alarm = False).

## Reading guide
- If B2 (format only) is close to B3, the model mostly learns format/source, not attack content.
- AUC near 1.0 in the source probe means the sources are separable by format: slice and cross-source results matter more than val_all.
- `normal_suspect(flag_rate)`: SR-BH 'normal' rows that match attack-like regexes. A HIGH `fpr_normal` there is GOOD (the model flags what the label missed); a low value means the model learned the label noise.
- `normal_clean`: its `fpr_normal` is the false-alarm rate once suspect rows are removed. `val_without_suspect_normal` is val_all without them.
- `style_uncertain`: val rows where the format-only model is not confident. B3 > B2 here is the evidence that content features add information beyond format.
- `len[a,b)|source`: results inside a length bin of ONE source, where length alone cannot decide.
- A cross-source drop (cross:a->b far below source:b) means the model does not generalize across sources.

## Limitations (next to the numbers)
- Dev only. Claimable now: **No**. The test split is untouched and no gate threshold is set (`stop_criteria.json`).
- Labels come from ModSecurity CRS (SR-BH) and attack tools (HttpParams); they are not hand-checked.
- Groups are heuristic skeletons; ambiguous groups (seen under two labels) were excluded in M1, so these numbers cover unambiguous requests only.
- Public data, not the target site's traffic. `xss` has one source and few groups: its intervals are very wide.
- Training rows were capped per (label, source); prevalence in the data is not preserved.
