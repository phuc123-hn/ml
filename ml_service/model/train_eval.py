"""DEV-ONLY model run: baselines B0/B2/B3, per-source slices, cross-source test, source probe, permutation check.

Reads train and val only (test is locked until M5). Writes counts and metrics, never request text.
Run from the repo root:  python ml_service/model/train_eval.py
Exit codes: 0 ok, 2 input files missing or hashes differ from split_manifest.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import re
import sys
import time
from pathlib import Path

import numpy as np
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold, cross_val_predict

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import data  # noqa: E402
import features  # noqa: E402
import metrics  # noqa: E402

def subset(d, m):
    return {k: v[m] for k, v in d.items()}


STATS = ["macro_f1", "fpr_normal", "recall_sqli", "recall_xss", "precision_sqli", "precision_xss"]


def build_runner(cfg, tr, va, ttr, tva):
    """Models and their feature matrices (computed once). ttr/tva are the normalized texts."""
    str_, sva = features.style_matrix(tr["text"]), features.style_matrix(va["text"])
    hgb = lambda: HistGradientBoostingClassifier(max_iter=cfg["hgb_max_iter"], early_stopping=False,
                                                 class_weight="balanced", random_state=cfg["seed"])
    return {"B0_majority": (lambda: DummyClassifier(strategy="most_frequent"), str_, sva),
            "B2_style_hgb": (hgb, str_, sva),
            "B3_char_ngram_lr": (lambda: features.ngram_lr(cfg), ttr, tva)}


def add_rows(rows, confusions, model, slice_name, y, p, groups, cfg):
    cm = metrics.confusion(y, p)
    s = metrics.summary(cm)
    ci, g = metrics.group_bootstrap(groups, y, p, STATS, cfg["bootstrap_B"], cfg["seed"])
    for k in STATS:
        if not np.isnan(s[k]):
            rows.append({"model": model, "slice": slice_name, "metric": k, "value": round(s[k], 4),
                         "ci_lo": round(ci[k][0], 4), "ci_hi": round(ci[k][1], 4), "n_rows": len(y), "n_groups": g})
    for l in metrics.LABELS:
        rows.append({"model": model, "slice": slice_name, "metric": f"support_{l}", "value": s[f"support_{l}"],
                     "ci_lo": "", "ci_hi": "", "n_rows": len(y), "n_groups": g})
    confusions[f"{model}|{slice_name}"] = cm.tolist()


def probe(cfg, tr, runner, label, a, b, feat):
    """Can the SOURCE be predicted from the features, among rows of one label? (group-aware CV, AUC)"""
    sel = []
    for s in (a, b):
        idx = np.flatnonzero((tr["label"] == label) & (tr["source"] == s))
        sel.append(idx[np.argsort(tr["rank"][idx])[: cfg["probe_cap_per_source"]]])
    idx = np.concatenate(sel)
    y = (tr["source"][idx] == b).astype(int)
    groups = tr["group"][idx]
    if len(set(groups)) < 5 or y.min() == y.max():
        return None
    make, xtr, _ = runner[feat]
    p = cross_val_predict(make(), xtr[idx], y, groups=groups, cv=GroupKFold(n_splits=5), method="predict_proba")[:, 1]
    return {"label": label, "source_a": a, "source_b": b, "features": feat, "n_rows": len(idx),
            "n_groups": len(set(groups)), "auc": round(float(roc_auc_score(y, p)), 4)}


def run(cfg, root: Path, verify: bool = True, tag: str = "") -> int:
    P = {k: root / v for k, v in cfg["paths"].items()}
    for k in ("records", "split", "manifest"):
        if not P[k].exists():
            print(f"missing input: {P[k]} (run the M1 pipeline first)", file=sys.stderr)
            return 2
    man = json.loads(P["manifest"].read_text(encoding="utf-8"))
    hashes = {"records_sha256": data.sha256_file(P["records"]), "split_sha256": data.sha256_file(P["split"])}
    if verify and any(hashes[k] != man[k] for k in hashes):
        print("input hashes differ from split_manifest.json: re-run step1..step3 or pass --no-verify", file=sys.stderr)
        return 2
    t0 = time.time()
    sp = data.load_splits(P["split"], P["records"], {"train": cfg["train_cap_per_label_source"], "val": None})
    tr, va = sp["train"], sp["val"]
    ntr = np.array([features.norm(x) for x in tr["text"]], dtype=object)
    nva = np.array([features.norm(x) for x in va["text"]], dtype=object)
    susp_re = re.compile("|".join(f"(?:{p})" for p in cfg["suspect_patterns"]))
    s_tr = np.array([bool(susp_re.search(x)) for x in ntr]) & (tr["label"] == "normal")
    s_va = np.array([bool(susp_re.search(x)) for x in nva]) & (va["label"] == "normal")
    share = lambda s, d: round(float(s.sum() / max(1, (d["label"] == "normal").sum())), 4)
    suspect_info = {"suspect_share_train_normal": share(s_tr, tr), "suspect_share_val_normal": share(s_va, va)}
    if cfg.get("drop_suspect_normal_in_train"):
        keep = ~s_tr
        tr, ntr, s_tr = subset(tr, keep), ntr[keep], s_tr[keep]
        suspect_info["suspect_share_train_normal"] = 0.0
    runner = build_runner(cfg, tr, va, ntr, nva)
    rows, confusions, fits, preds = [], {}, {}, {}
    for name, (make, xtr, xva) in runner.items():
        est = make().fit(xtr, tr["label"])
        fits[name] = {"n_iter": int(np.max(getattr(est[-1] if hasattr(est, "steps") else est, "n_iter_", 0)))}
        pred = est.predict(xva)
        preds[name] = (est, pred)
        add_rows(rows, confusions, name, "val_all", va["label"], pred, va["group"], cfg)
        for s in sorted(set(va["source"])):
            m = va["source"] == s
            add_rows(rows, confusions, name, f"source:{s}", va["label"][m], pred[m], va["group"][m], cfg)
    # extra slices: suspect-normal (label noise), style-uncertain rows, length bins inside one source
    minr = cfg["min_rows_slice"]
    unc = preds["B2_style_hgb"][0].predict_proba(runner["B2_style_hgb"][2]).max(axis=1) < cfg["uncertain_max_prob"]
    extra = {"val_without_suspect_normal": ~s_va, "normal_clean": (va["label"] == "normal") & ~s_va,
             "normal_suspect(flag_rate)": s_va, "style_uncertain": unc}
    ln = np.array([len(x) for x in va["text"]])
    edges = cfg["len_bins"]
    for s in sorted(set(va["source"])):
        for a, b in zip(edges[:-1], edges[1:]):
            m = (va["source"] == s) & (ln >= a) & (ln < b) & ~s_va
            if min((va["label"][m] == l).sum() for l in ("normal", "sqli")) >= minr:
                extra[f"len[{a},{b})|{s}"] = m
    for sl, m in extra.items():
        if m.sum() < minr:
            continue
        for name in ("B2_style_hgb", "B3_char_ngram_lr"):
            add_rows(rows, confusions, name, sl, va["label"][m], preds[name][1][m], va["group"][m], cfg)
    # cross-source (normal vs sqli only): train on one source, evaluate on the other
    sources = sorted(set(tr["source"]) & set(va["source"]))
    for name in ("B2_style_hgb", "B3_char_ngram_lr"):
        make, xtr, xva = runner[name]
        for a in sources:
            for b in sources:
                if a == b:
                    continue
                mt = (tr["source"] == a) & np.isin(tr["label"], ["normal", "sqli"])
                mv = (va["source"] == b) & np.isin(va["label"], ["normal", "sqli"])
                if len(set(tr["label"][mt])) < 2 or not mv.any():
                    continue
                pred = make().fit(xtr[mt], tr["label"][mt]).predict(xva[mv])
                add_rows(rows, confusions, name, f"cross:{a}->{b}", va["label"][mv], pred, va["group"][mv], cfg)
    # source probe
    probes = []
    for label in ("normal", "sqli"):
        for i, a in enumerate(sources):
            for b in sources[i + 1:]:
                for feat in ("B2_style_hgb", "B3_char_ngram_lr"):
                    r = probe(cfg, tr, runner, label, a, b, feat)
                    if r:
                        probes.append(r)
    # permutation sanity check: shuffled labels must give near-chance scores
    make, xtr, xva = runner["B3_char_ngram_lr"]
    yperm = np.random.default_rng(cfg["seed"]).permutation(tr["label"])
    perm = metrics.summary(metrics.confusion(va["label"], make().fit(xtr, yperm).predict(xva)))["macro_f1"]

    out = P["out_dir"]
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"model_dev_metrics{tag}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(out / f"source_probe{tag}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["label", "source_a", "source_b", "features", "n_rows", "n_groups", "auc"])
        w.writeheader()
        w.writerows(probes)
    used = {f"{l}|{s}": int(((tr["label"] == l) & (tr["source"] == s)).sum()) for l in metrics.LABELS for s in sources}
    run_info = {"config_version": cfg["config_version"], "config": cfg, "inputs": hashes, "manifest_config": man["config_version"],
                "train_rows_used": {k: v for k, v in used.items() if v}, "val_rows": int(len(va["id"])),
                **suspect_info, "drop_suspect_normal_in_train": bool(cfg.get("drop_suspect_normal_in_train")),
                "n_style_uncertain_val_rows": int(unc.sum()), "extra_slices": sorted(extra),
                "permutation_macro_f1": round(float(perm), 4), "permutation_alarm": bool(perm > cfg["permutation_alarm_macro_f1"]),
                "fits": fits, "confusions": confusions, "seconds": round(time.time() - t0, 1),
                "versions": {"python": platform.python_version(), "sklearn": sklearn.__version__, "numpy": np.__version__},
                "claimable_now": False, "test_split_touched": False,
                "gate": "NOT_EVALUATED: no candidate beyond the baseline yet; max_fpr_normal is not set in stop_criteria.json"}
    (out / f"model_dev_run{tag}.json").write_text(json.dumps(run_info, indent=2), encoding="utf-8")
    P["report"].with_name(P["report"].stem + tag + P["report"].suffix).write_text(report_md(rows, probes, run_info), encoding="utf-8")
    print(f"done in {run_info['seconds']}s; permutation macro-F1={run_info['permutation_macro_f1']} "
          f"(alarm={run_info['permutation_alarm']}); outputs in {out}")
    return 0


def report_md(rows, probes, info) -> str:
    def cell(model, sl, metric):
        for r in rows:
            if (r["model"], r["slice"], r["metric"]) == (model, sl, metric):
                ci = f" [{r['ci_lo']}, {r['ci_hi']}]" if r["ci_lo"] != "" else ""
                return f"{r['value']}{ci}"
        return "-"
    models = ["B0_majority", "B2_style_hgb", "B3_char_ngram_lr"]
    slices = sorted({r["slice"] for r in rows if r["model"] == "B3_char_ngram_lr"})
    L = ["# Model dev report (DEV ONLY, not a measurement)", "",
         f"Config `{info['config_version']}`; data from split config `{info['manifest_config']}`. Validation split only; "
         "the test split was NOT touched. Counts and metrics only, no request content.", "",
         "## Validation metrics with 95% group-bootstrap intervals", "",
         "| Slice | Metric | " + " | ".join(models) + " |", "|---|---|" + "---|" * len(models)]
    for sl in slices:
        for m in ("macro_f1", "fpr_normal", "recall_sqli", "recall_xss"):
            vals = [cell(mod, sl, m) for mod in models]
            if any(v != "-" for v in vals):
                L.append(f"| {sl} | {m} | " + " | ".join(vals) + " |")
    L += ["", "## Source probe (can the source be predicted from the features, within one label?)", "",
          "| Label | Sources | Features | Rows | Groups | AUC |", "|---|---|---|---|---|---|"]
    L += [f"| {p['label']} | {p['source_a']} vs {p['source_b']} | {p['features']} | {p['n_rows']} | {p['n_groups']} | {p['auc']} |" for p in probes]
    L += ["", f"Permutation check (shuffled train labels, B3): macro-F1 = {info['permutation_macro_f1']} "
          f"(alarm = {info['permutation_alarm']}).", "",
          "## Reading guide",
          "- If B2 (format only) is close to B3, the model mostly learns format/source, not attack content.",
          "- AUC near 1.0 in the source probe means the sources are separable by format: slice and cross-source results matter more than val_all.",
          "- `normal_suspect(flag_rate)`: SR-BH 'normal' rows that match attack-like regexes. A HIGH `fpr_normal` there is GOOD (the model flags what the label missed); a low value means the model learned the label noise.",
          "- `normal_clean`: its `fpr_normal` is the false-alarm rate once suspect rows are removed. `val_without_suspect_normal` is val_all without them.",
          "- `style_uncertain`: val rows where the format-only model is not confident. B3 > B2 here is the evidence that content features add information beyond format.",
          "- `len[a,b)|source`: results inside a length bin of ONE source, where length alone cannot decide.",
          "- A cross-source drop (cross:a->b far below source:b) means the model does not generalize across sources.",
          "", "## Limitations (next to the numbers)",
          "- Dev only. Claimable now: **No**. The test split is untouched and no gate threshold is set (`stop_criteria.json`).",
          "- Labels come from ModSecurity CRS (SR-BH) and attack tools (HttpParams); they are not hand-checked.",
          "- Groups are heuristic skeletons; ambiguous groups (seen under two labels) were excluded in M1, so these numbers cover unambiguous requests only.",
          "- Public data, not the target site's traffic. `xss` has one source and few groups: its intervals are very wide.",
          "- Training rows were capped per (label, source); prevalence in the data is not preserved.", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--config", default=str(HERE / "model_config.json"))
    ap.add_argument("--drop-suspect-train", action="store_true", help="remove regex-suspect 'normal' rows from TRAIN (val keeps them)")
    ap.add_argument("--tag", default="", help="suffix for output file names, e.g. cleantrain")
    ap.add_argument("--no-verify", action="store_true", help="skip the hash check against split_manifest.json")
    a = ap.parse_args(argv)
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    cfg["drop_suspect_normal_in_train"] = cfg.get("drop_suspect_normal_in_train") or a.drop_suspect_train
    return run(cfg, Path(a.root).resolve(), not a.no_verify, f"_{a.tag}" if a.tag else "")


if __name__ == "__main__":
    sys.exit(main())
