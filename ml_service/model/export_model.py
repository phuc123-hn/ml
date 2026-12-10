"""export_model.py - train the B3-like model on the TRAIN split and save it WITHOUT pickle.

Writes  <out>/b3_dev.bin  (float64 little-endian: idf, coef, intercept)
        <out>/b3_dev.json (model card: config, input hashes, dev metrics, parity check, limits)
The TEST split is never read. Metrics in the card are VALIDATION, dev only, no confidence intervals.
Requires numpy + scikit-learn (training only; serving uses b3_infer.py, standard library).

  python ml_service/model/export_model.py --root .                 # trains without the heuristic suspect-normal rows
  python ml_service/model/export_model.py --root . --keep-suspect  # trains on all rows
"""
import argparse, csv, hashlib, json, re, sys, time
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer, TfidfTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b3_infer  # noqa: E402

SEED, CAP, NF, NGRAM = 20261207, 20000, 262144, (2, 5)
SUSPECT = [r"\bunion\b.{0,40}\bselect\b", r"information_schema", r"\bsleep\s*\(", r"\bwaitfor\s+delay\b",
           r"'\s*or\s*'", r"\b1\s*=\s*1\b", r"\border\s+by\s+\d", r"<script", r"\bon(error|load)\s*=",
           r"javascript:", r"\balert\s*\(", r"/etc/passwd", r"\bcat\s+/", r"\.\./"]
SRX = [re.compile(p, re.I) for p in SUSPECT]
is_suspect = lambda t: any(r.search(t) for r in SRX)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load(records, split, drop_suspect):
    sp = {}
    with open(split, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["split"] in ("train", "val"):                      # test stays locked
                sp[r["record_id"]] = (r["split"], r["label"], r["source"])
    buckets, val = {}, []
    with open(records, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            s = sp.get(d["record_id"])
            if not s:
                continue
            t = d["request_input"]
            if s[0] == "val":
                val.append((t, s[1], s[2]))
            elif not (drop_suspect and s[1] == "normal" and s[2] == "sr_bh_2020" and is_suspect(t)):
                buckets.setdefault((s[1], s[2]), []).append((t, s[1]))
    rng = np.random.RandomState(SEED)
    X, y, used = [], [], {}
    for k in sorted(buckets):
        rows = buckets[k]
        if len(rows) > CAP:
            rows = [rows[i] for i in sorted(rng.choice(len(rows), CAP, replace=False))]
        used["%s|%s" % k] = len(rows)
        X += [r[0] for r in rows]; y += [r[1] for r in rows]
    return X, y, used, val


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--records"); ap.add_argument("--split"); ap.add_argument("--manifest")
    ap.add_argument("--out"); ap.add_argument("--keep-suspect", action="store_true")
    ap.add_argument("--no-verify", action="store_true")
    a = ap.parse_args()
    root = Path(a.root)
    rec = Path(a.records or root / "ml_service/data/interim/records.jsonl")
    spl = Path(a.split or root / "ml_service/data/processed/split.csv")
    man = Path(a.manifest or root / "ml_service/data/processed/split_manifest.json")
    out = Path(a.out or root / "ml_service/model/artifacts"); out.mkdir(parents=True, exist_ok=True)
    m = json.loads(man.read_text(encoding="utf-8"))
    rs, ss = sha256(rec), sha256(spl)
    if not a.no_verify and (rs != m["records_sha256"] or ss != m["split_sha256"]):
        sys.exit("input hashes differ from split_manifest.json (use --no-verify to override)")
    t0 = time.time()
    drop = not a.keep_suspect
    X, y, used, val = load(rec, spl, drop)
    hv = HashingVectorizer(analyzer="char", ngram_range=NGRAM, n_features=NF, alternate_sign=False, norm=None, lowercase=True)
    tf = TfidfTransformer(sublinear_tf=True)
    clf = LogisticRegression(C=1.0, max_iter=300)
    clf.fit(tf.fit_transform(hv.transform(X)), y)
    classes = [str(c) for c in clf.classes_]
    blob = np.concatenate([tf.idf_, clf.coef_.ravel(), clf.intercept_]).astype("<f8").tobytes()
    (out / "b3_dev.bin").write_bytes(blob)

    # validation (dev only)
    vt = [v[0] for v in val]; vy = np.array([v[1] for v in val]); vs = np.array([v[2] for v in val])
    P = clf.predict_proba(tf.transform(hv.transform(vt)))
    pred = np.array(classes)[P.argmax(1)]
    sus = np.array([is_suspect(t) and l == "normal" and s == "sr_bh_2020" for t, l, s in val])
    nrm = vy == "normal"
    metrics = {
        "split": "val", "n_rows": int(len(val)), "note": "dev only; no confidence intervals; not a measurement",
        "macro_f1_all": round(float(f1_score(vy, pred, labels=classes, average="macro", zero_division=0)), 4),
        "fpr_normal_all": round(float((pred[nrm] != "normal").mean()), 4),
        "fpr_normal_without_suspect": round(float((pred[nrm & ~sus] != "normal").mean()), 4),
        "suspect_normal_flag_rate": round(float((pred[sus] != "normal").mean()), 4),
        "recall_sqli": round(float((pred[vy == "sqli"] == "sqli").mean()), 4),
        "recall_xss": round(float((pred[vy == "xss"] == "xss").mean()), 4),
        "n_normal": int(nrm.sum()), "n_suspect_normal": int(sus.sum()),
    }

    card = {
        "format": "b3-linear-v1", "model_id": "b3-dev-%s" % ("keepsuspect" if a.keep_suspect else "cleantrain"),
        "status": "DEV ONLY. Advisory scores, never block. Not measured; test split untouched.",
        "claimable": False, "created": time.strftime("%Y-%m-%d"), "classes": classes, "n_features": NF,
        "ngram_range": list(NGRAM), "lowercase": True, "sublinear_tf": True, "smooth_idf": True, "norm": "l2",
        "bin_file": "b3_dev.bin", "bin_sha256": hashlib.sha256(blob).hexdigest(),
        "layout": {"dtype": "float64-le", "order": ["idf[n_features]", "coef[n_classes][n_features]", "intercept[n_classes]"]},
        "trained_on": {"split": "train", "rows_used": used, "cap_per_label_source": CAP, "seed": SEED,
                       "drop_suspect_normal": drop, "logreg": {"C": 1.0, "max_iter": 300, "n_iter": [int(i) for i in clf.n_iter_]}},
        "inputs_sha256": {"records": rs, "split": ss}, "manifest_config": m.get("config_version"),
        "versions": {"python": sys.version.split()[0], "sklearn": __import__("sklearn").__version__, "numpy": np.__version__},
        "val_dev_metrics": metrics, "decision_threshold": None,
        "limitations": [
            "Labels are not hand-checked; SR-BH 'normal' contains attack requests (157 sampled rows hand-checked as attacks; LFI/RCE rows not reviewed).",
            "Format alone separates the sources (source-probe AUC 1.0); the model may mostly learn format.",
            "Trained on path+query strings (SR-BH) and bare parameter strings (HttpParams); it does not see POST bodies.",
            "xss has one source and few groups. No decision threshold is set (max_fpr_normal is null in stop_criteria.json).",
            "This is a rebuild of B3 (drop-then-cap sampling), not the exact model behind the earlier B3 numbers.",
            "The weights contain no request text, but they are derived from public data that includes email- and IP-like strings."]}
    # parity: standard-library inference vs scikit-learn probabilities on real validation rows
    (out / "b3_dev.json").write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
    mdl = b3_infer.B3Model(out / "b3_dev.json")
    rng = np.random.RandomState(1); idx = rng.choice(len(val), min(1500, len(val)), replace=False)
    worst = 0.0
    for i in idx:
        p = mdl.predict_proba(vt[i][:2048])
        ref = clf.predict_proba(tf.transform(hv.transform([vt[i][:2048]])))[0]
        worst = max(worst, max(abs(p[c] - ref[j]) for j, c in enumerate(classes)))
    card["parity_check"] = {"rows": int(len(idx)), "max_abs_prob_diff": float("%.3g" % worst), "tolerance": 1e-8}
    if worst > 1e-8:
        sys.exit("PARITY FAILED: max diff %.3g" % worst)
    (out / "b3_dev.json").write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
    print("trained+saved in %.0fs; rows used: %s" % (time.time() - t0, used))
    print("val dev metrics:", json.dumps(metrics))
    print("parity (stdlib vs sklearn): rows=%d max_abs_diff=%.3g" % (len(idx), worst))
    print("bin sha256:", card["bin_sha256"])


if __name__ == "__main__":
    main()
