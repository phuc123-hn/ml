r"""
predict_demo.py  --  ILLUSTRATION ONLY, not a measurement.

Trains a char n-gram + tf-idf + logistic regression model (B3-like) from the
TRAIN split of the M1 data, then labels requests you give it.
 - The TEST split is never read (rows with split == "test" are skipped).
 - No joblib / pickle is written or loaded. The model lives in memory only.
 - Requires: numpy, scikit-learn (the .venv-ml of ml-main has both).

Usage (PowerShell, from the ml-main folder):
  .venv-ml\Scripts\python.exe predict_demo.py --text "/index.php?id=1' OR '1'='1"
  .venv-ml\Scripts\python.exe predict_demo.py --file my_requests.txt     # one request per line
  .venv-ml\Scripts\python.exe predict_demo.py                            # interactive, empty line to quit
  add --drop-suspect to train without the heuristic suspect-normal rows
  add --no-verify to skip the SHA-256 check against split_manifest.json
"""
import argparse, csv, hashlib, json, re, sys, time
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer, TfidfTransformer
from sklearn.linear_model import LogisticRegression

SEED = 20261207
CAP = 20000
LABELS = ["normal", "sqli", "xss"]
SUSPECT = [r"\bunion\b.{0,40}\bselect\b", r"information_schema", r"\bsleep\s*\(", r"\bwaitfor\s+delay\b",
           r"'\s*or\s*'", r"\b1\s*=\s*1\b", r"\border\s+by\s+\d", r"<script", r"\bon(error|load)\s*=",
           r"javascript:", r"\balert\s*\(", r"/etc/passwd", r"\bcat\s+/", r"\.\./"]
SUSPECT_RX = [re.compile(p, re.I) for p in SUSPECT]


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def find(root, rel):
    p = Path(root) / rel
    if not p.exists():
        sys.exit("missing file: %s" % p)
    return p


def load_train(records, split, drop_suspect, want_val=False):
    sp = {}
    with open(split, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["split"] == "test":
                continue                                  # test stays locked
            if r["split"] == "train" or (want_val and r["split"] == "val"):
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
                continue
            if drop_suspect and s[1] == "normal" and s[2] == "sr_bh_2020" and any(r.search(t) for r in SUSPECT_RX):
                continue
            buckets.setdefault((s[1], s[2]), []).append((t, s[1]))
    rng = np.random.RandomState(SEED)
    X, y, used = [], [], {}
    for k in sorted(buckets):
        rows = buckets[k]
        if len(rows) > CAP:
            idx = rng.choice(len(rows), CAP, replace=False)
            rows = [rows[i] for i in sorted(idx)]
        used["%s|%s" % k] = len(rows)
        X += [r[0] for r in rows]
        y += [r[1] for r in rows]
    return X, y, used, val


def build(X, y):
    hv = HashingVectorizer(analyzer="char", ngram_range=(2, 5), n_features=262144,
                           alternate_sign=False, norm=None, lowercase=True)
    tf = TfidfTransformer(sublinear_tf=True)
    A = tf.fit_transform(hv.transform(X))
    clf = LogisticRegression(C=1.0, max_iter=300)
    clf.fit(A, y)
    return lambda texts: clf.predict_proba(tf.transform(hv.transform(texts))), list(clf.classes_)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--text", action="append", default=[])
    ap.add_argument("--file")
    ap.add_argument("--drop-suspect", action="store_true")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--records")
    ap.add_argument("--split")
    ap.add_argument("--manifest")
    a = ap.parse_args()
    rec = Path(a.records) if a.records else find(a.root, "ml_service/data/interim/records.jsonl")
    spl = Path(a.split) if a.split else find(a.root, "ml_service/data/processed/split.csv")
    man = Path(a.manifest) if a.manifest else find(a.root, "ml_service/data/processed/split_manifest.json")
    if not a.no_verify:
        m = json.loads(man.read_text(encoding="utf-8"))
        if sha256(rec) != m["records_sha256"] or sha256(spl) != m["split_sha256"]:
            sys.exit("input hashes differ from split_manifest.json (use --no-verify to override)")
        print("hash check: OK")
    t0 = time.time()
    X, y, used, _ = load_train(rec, spl, a.drop_suspect)
    print("train rows used:", used)
    predict, classes = build(X, y)
    print("trained in %.0fs. ILLUSTRATION ONLY: not a measurement; the test split was not read.\n" % (time.time() - t0))

    def show(texts):
        P = predict(texts)
        for t, p in zip(texts, P):
            i = int(np.argmax(p))
            shown = t if len(t) <= 80 else t[:77] + "..."
            probs = "  ".join("%s=%.3f" % (c, v) for c, v in zip(classes, p))
            print("%-6s  %s\n        %s" % (classes[i], probs, shown))
            if not t.startswith("/"):
                print("        note: input does not start with '/'; SR-BH rows are path+query, HttpParams rows are bare params")

    texts = list(a.text)
    if a.file:
        texts += [l.rstrip("\r\n") for l in open(a.file, encoding="utf-8") if l.strip()]
    if texts:
        show(texts)
    else:
        print("type a request, empty line to quit")
        while True:
            try:
                s = input("> ")
            except EOFError:
                break
            if not s.strip():
                break
            show([s])


if __name__ == "__main__":
    main()
