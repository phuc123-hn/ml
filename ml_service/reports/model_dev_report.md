# Model dev report (DEV ONLY, not a measurement)

Config `model-dev-0.2`; data from split config `m1-0.2`. Validation split only; the test split was NOT touched. Counts and metrics only, no request content.

## Validation metrics with 95% group-bootstrap intervals

| Slice | Metric | B0_majority | B2_style_hgb | B3_char_ngram_lr |
|---|---|---|---|---|
| cross:httpparams->sr_bh_2020 | macro_f1 | - | 0.6964 [0.6665, 0.7209] | 0.5931 [0.5694, 0.6173] |
| cross:httpparams->sr_bh_2020 | fpr_normal | - | 0.5207 [0.4759, 0.5808] | 0.0009 [0.0002, 0.0021] |
| cross:httpparams->sr_bh_2020 | recall_sqli | - | 0.8886 [0.8741, 0.9044] | 0.4248 [0.4044, 0.4443] |
| cross:sr_bh_2020->httpparams | macro_f1 | - | 0.919 [0.5653, 0.9803] | 0.9691 [0.8842, 0.9829] |
| cross:sr_bh_2020->httpparams | fpr_normal | - | 0.1921 [0.0331, 0.8846] | 0.0064 [0.0012, 0.0323] |
| cross:sr_bh_2020->httpparams | recall_sqli | - | 0.9921 [0.9861, 0.997] | 0.9624 [0.9499, 0.9741] |
| len[10,30)|httpparams | macro_f1 | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[10,30)|httpparams | fpr_normal | - | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| len[10,30)|httpparams | recall_sqli | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[10,30)|httpparams | recall_xss | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[10,30)|sr_bh_2020 | macro_f1 | - | 0.9927 [0.9815, 0.9993] | 0.9158 [0.8499, 0.9762] |
| len[10,30)|sr_bh_2020 | fpr_normal | - | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| len[10,30)|sr_bh_2020 | recall_sqli | - | 0.9897 [0.9721, 0.9989] | 0.8769 [0.7588, 0.963] |
| len[120,1000000)|sr_bh_2020 | macro_f1 | - | 0.9919 [0.9868, 0.9956] | 0.9693 [0.959, 0.9779] |
| len[120,1000000)|sr_bh_2020 | fpr_normal | - | 0.0 [0.0, 0.0] | 0.0048 [0.0, 0.0125] |
| len[120,1000000)|sr_bh_2020 | recall_sqli | - | 0.9984 [0.9974, 0.9991] | 0.9939 [0.9918, 0.9955] |
| len[30,60)|httpparams | macro_f1 | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[30,60)|httpparams | fpr_normal | - | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| len[30,60)|httpparams | recall_sqli | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[30,60)|httpparams | recall_xss | - | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| len[30,60)|sr_bh_2020 | macro_f1 | - | 0.9959 [0.9934, 0.9977] | 0.9641 [0.9451, 0.9747] |
| len[30,60)|sr_bh_2020 | fpr_normal | - | 0.0035 [0.0011, 0.0068] | 0.0032 [0.0004, 0.0074] |
| len[30,60)|sr_bh_2020 | recall_sqli | - | 0.9964 [0.994, 0.9984] | 0.9557 [0.9392, 0.9704] |
| len[60,120)|sr_bh_2020 | macro_f1 | - | 0.9925 [0.9893, 0.9951] | 0.9578 [0.9488, 0.9663] |
| len[60,120)|sr_bh_2020 | fpr_normal | - | 0.0084 [0.0035, 0.0143] | 0.0044 [0.001, 0.0086] |
| len[60,120)|sr_bh_2020 | recall_sqli | - | 0.9953 [0.9926, 0.9971] | 0.958 [0.9504, 0.9661] |
| normal_clean | macro_f1 | - | 0.9971 [0.9949, 0.9986] | 0.9982 [0.9968, 0.9993] |
| normal_clean | fpr_normal | - | 0.0057 [0.0028, 0.0101] | 0.0035 [0.0014, 0.0064] |
| normal_suspect(flag_rate) | macro_f1 | - | 0.999 [0.9984, 0.9996] | 0.9972 [0.9947, 0.9992] |
| normal_suspect(flag_rate) | fpr_normal | - | 0.0019 [0.0007, 0.0031] | 0.0055 [0.0017, 0.0106] |
| source:httpparams | macro_f1 | 0.2643 [0.2084, 0.314] | 0.9953 [0.9859, 1.0] | 0.9997 [0.9979, 1.0] |
| source:httpparams | fpr_normal | 1.0 [1.0, 1.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| source:httpparams | recall_sqli | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] | 0.9994 [0.9981, 1.0] |
| source:httpparams | recall_xss | 0.0 [0.0, 0.0] | 0.974 [0.9267, 1.0] | 1.0 [1.0, 1.0] |
| source:sr_bh_2020 | macro_f1 | 0.4141 [0.4052, 0.4237] | 0.9949 [0.9932, 0.9963] | 0.9681 [0.9615, 0.9738] |
| source:sr_bh_2020 | fpr_normal | 1.0 [1.0, 1.0] | 0.005 [0.0024, 0.0077] | 0.0043 [0.0021, 0.007] |
| source:sr_bh_2020 | recall_sqli | 1.0 [1.0, 1.0] | 0.9961 [0.9943, 0.9974] | 0.9634 [0.9559, 0.9701] |
| style_uncertain | macro_f1 | - | 0.5246 [0.4902, 0.8254] | 0.9157 [0.8213, 0.9441] |
| style_uncertain | fpr_normal | - | 0.2843 [0.1771, 0.4024] | 0.1422 [0.0343, 0.2915] |
| style_uncertain | recall_sqli | - | 0.8559 [0.8025, 0.8964] | 0.8955 [0.8467, 0.933] |
| style_uncertain | recall_xss | - | 0.0 [0.0, 0.0] | 1.0 [1.0, 1.0] |
| val_all | macro_f1 | 0.2755 [0.2677, 0.2819] | 0.9924 [0.9852, 0.997] | 0.9713 [0.9525, 0.9827] |
| val_all | fpr_normal | 1.0 [1.0, 1.0] | 0.0047 [0.0024, 0.0076] | 0.0041 [0.0019, 0.0067] |
| val_all | recall_sqli | 1.0 [1.0, 1.0] | 0.9962 [0.9949, 0.9975] | 0.965 [0.9585, 0.9712] |
| val_all | recall_xss | 0.0 [0.0, 0.0] | 0.974 [0.9342, 1.0] | 1.0 [1.0, 1.0] |
| val_without_suspect_normal | macro_f1 | - | 0.9917 [0.9834, 0.9967] | 0.9752 [0.9695, 0.98] |
| val_without_suspect_normal | fpr_normal | - | 0.0057 [0.0027, 0.0096] | 0.0035 [0.0013, 0.0063] |
| val_without_suspect_normal | recall_sqli | - | 0.9962 [0.9947, 0.9976] | 0.965 [0.9577, 0.9712] |
| val_without_suspect_normal | recall_xss | - | 0.974 [0.9262, 1.0] | 1.0 [1.0, 1.0] |

## Source probe (can the source be predicted from the features, within one label?)

| Label | Sources | Features | Rows | Groups | AUC |
|---|---|---|---|---|---|
| normal | httpparams vs sr_bh_2020 | B2_style_hgb | 17217 | 5579 | 1.0 |
| normal | httpparams vs sr_bh_2020 | B3_char_ngram_lr | 17217 | 5579 | 0.9991 |
| sqli | httpparams vs sr_bh_2020 | B2_style_hgb | 22646 | 15229 | 1.0 |
| sqli | httpparams vs sr_bh_2020 | B3_char_ngram_lr | 22646 | 15229 | 1.0 |

Permutation check (shuffled train labels, B3): macro-F1 = 0.2852 (alarm = False).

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
