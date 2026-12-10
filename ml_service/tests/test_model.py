"""Tests for the model harness (ml_service/model). Small FAKE fixtures only. Plain unittest."""
import csv
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score, precision_score, recall_score

MODEL = Path(__file__).resolve().parents[1] / "model"
sys.path.insert(0, str(MODEL))
import data  # noqa: E402
import features  # noqa: E402
import metrics  # noqa: E402
import train_eval  # noqa: E402

CFG = json.loads((MODEL / "model_config.json").read_text(encoding="utf-8"))
CFG.update({"bootstrap_B": 30, "n_features": 2 ** 14, "hgb_max_iter": 20, "min_rows_slice": 5, "uncertain_max_prob": 0.999})
MARKERS = ("SECRETMARKER", "alert(", "union select")
SPEC = [("normal", "sr_bh_2020", lambda i: f"/blog/post-{i}?page={i % 7}"),
        ("normal", "httpparams", lambda i: f"name=w{i}&mail=a{i}%40example.invalid"),
        ("normal", "sr_bh_2020", lambda i: f"/blog/post?q=sleep(15)&n={i}"),      # attack-looking rows labeled normal
        ("sqli", "sr_bh_2020", lambda i: f"/shop/item?id={i}' or '{i}'='{i}"),
        ("sqli", "httpparams", lambda i: f"{i} union select null,{i}-- "),
        ("xss", "httpparams", lambda i: f"<script>alert({i})</script>")]


def make_fixture(root: Path, leak=False):
    interim, processed = root / "ml_service/data/interim", root / "ml_service/data/processed"
    interim.mkdir(parents=True), processed.mkdir(parents=True)
    rows, recs = [], []
    for k, (lab, src, fn) in enumerate(SPEC):
        for i in range(120):
            g = i // 3
            split = "train" if g % 5 < 3 else ("val" if g % 5 == 3 else "test")
            rows.append([f"{src}:{lab}{k}_{i}", split, lab, src, f"{lab}:{src}:g{g}"])
            recs.append({"record_id": f"{src}:{lab}{k}_{i}", "request_input": fn(i) + (" SECRETMARKER" if i == 0 else "")})
    if leak:
        rows[0][1] = "test"                      # same group as rows 1 and 2 (train)
    with open(processed / "split.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["record_id", "split", "label", "source", "group_id"])
        w.writerows(rows)
    with open(interim / "records.jsonl", "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in recs)
    man = {"config_version": "fixture", "records_sha256": data.sha256_file(interim / "records.jsonl"),
           "split_sha256": data.sha256_file(processed / "split.csv")}
    (processed / "split_manifest.json").write_text(json.dumps(man), encoding="utf-8")


class ModelTests(unittest.TestCase):
    def fixture(self, **kw):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        make_fixture(root, **kw)
        return root, {k: root / v for k, v in CFG["paths"].items()}

    def test_metrics_match_sklearn(self):
        rng = np.random.default_rng(1)
        y = rng.choice(metrics.LABELS, 400, p=[0.5, 0.4, 0.1])
        p = np.where(rng.random(400) < 0.7, y, rng.choice(metrics.LABELS, 400))
        s = metrics.summary(metrics.confusion(y, p))
        present = list(metrics.LABELS)
        self.assertAlmostEqual(s["macro_f1"], f1_score(y, p, labels=present, average="macro", zero_division=0), places=9)
        self.assertAlmostEqual(s["recall_sqli"], recall_score(y, p, labels=["sqli"], average="macro"), places=9)
        self.assertAlmostEqual(s["precision_xss"], precision_score(y, p, labels=["xss"], average="macro", zero_division=0), places=9)
        n = (y == "normal").sum()
        self.assertAlmostEqual(s["fpr_normal"], ((y == "normal") & (p != "normal")).sum() / n, places=9)

    def test_macro_f1_ignores_classes_without_support(self):
        y, p = np.array(["normal", "normal", "sqli"]), np.array(["normal", "xss", "sqli"])
        self.assertAlmostEqual(metrics.summary(metrics.confusion(y, p))["macro_f1"],
                               f1_score(y, p, labels=["normal", "sqli"], average="macro"), places=9)

    def test_group_bootstrap_is_deterministic_and_brackets_the_estimate(self):
        rng = np.random.default_rng(2)
        groups = np.repeat(np.arange(60), 5)
        y = rng.choice(["normal", "sqli"], 300)
        p = np.where(rng.random(300) < 0.8, y, "normal")
        point = metrics.summary(metrics.confusion(y, p))["macro_f1"]
        a, g = metrics.group_bootstrap(groups, y, p, ["macro_f1"], 200, 5)
        b, _ = metrics.group_bootstrap(groups, y, p, ["macro_f1"], 200, 5)
        self.assertEqual(a, b)
        self.assertEqual(g, 60)
        self.assertLessEqual(a["macro_f1"][0], point)
        self.assertGreaterEqual(a["macro_f1"][1], point)

    def test_test_split_is_locked(self):
        root, P = self.fixture()
        with self.assertRaises(data.TestLocked):
            data.load_splits(P["split"], P["records"], {"test": None})
        with self.assertRaises(data.TestLocked):
            data.load_splits(P["split"], P["records"], {"train": None, "test": None})

    def test_group_crossing_splits_is_detected(self):
        root, P = self.fixture(leak=True)
        with self.assertRaises(data.GroupLeak):
            data.load_splits(P["split"], P["records"], {"train": None})

    def test_cap_is_per_label_and_source_and_deterministic(self):
        root, P = self.fixture()
        a = data.load_splits(P["split"], P["records"], {"train": 10})["train"]
        b = data.load_splits(P["split"], P["records"], {"train": 10})["train"]
        self.assertEqual(list(a["id"]), list(b["id"]))
        for lab, src, _ in SPEC:
            self.assertEqual(int(((a["label"] == lab) & (a["source"] == src)).sum()), 10)

    def test_stale_records_file_is_detected(self):
        root, P = self.fixture()
        lines = P["records"].read_text(encoding="utf-8").splitlines()[1:]
        P["records"].write_text("\n".join(lines) + "\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            data.load_splits(P["split"], P["records"], {"train": None, "val": None})

    def test_features_edge_cases(self):
        self.assertEqual(features.norm("a&not=2"), "a&not=2")              # no ';' -> not an entity
        self.assertEqual(features.norm("&lt;B&gt;  x"), "<b> x")
        self.assertTrue(np.isfinite(features.style_matrix([""])).all())    # empty input exists in the data (min length 0)
        self.assertEqual(features.style_matrix(["a", "/b?c=1"]).shape[0], 2)

    def test_end_to_end_writes_no_request_text_and_stays_honest(self):
        root, P = self.fixture()
        self.assertEqual(train_eval.run(CFG, root), 0)
        out = P["out_dir"]
        info = json.loads((out / "model_dev_run.json").read_text(encoding="utf-8"))
        self.assertFalse(info["claimable_now"])
        self.assertFalse(info["test_split_touched"])
        self.assertLess(info["permutation_macro_f1"], CFG["permutation_alarm_macro_f1"])
        with open(out / "model_dev_metrics.csv", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        f1 = [float(r["value"]) for r in rows if (r["model"], r["slice"], r["metric"]) == ("B3_char_ngram_lr", "val_all", "macro_f1")]
        self.assertGreater(f1[0], 0.9)                                      # separable fixture: the model can learn
        self.assertTrue((out / "source_probe.csv").exists())
        blob = "".join(p.read_text(encoding="utf-8") for p in list(out.glob("model_dev_*")) + [P["report"], out / "source_probe.csv"])
        for m in MARKERS:
            self.assertNotIn(m, blob)

    def test_suspect_normal_rows_are_reported_and_can_be_dropped_from_train(self):
        root, P = self.fixture()
        self.assertEqual(train_eval.run(CFG, root), 0)
        info = json.loads((P["out_dir"] / "model_dev_run.json").read_text(encoding="utf-8"))
        self.assertGreater(info["suspect_share_val_normal"], 0.2)            # the sleep(15) rows are 1/3 of normal sr_bh + part of all normal
        self.assertIn("normal_suspect(flag_rate)", info["extra_slices"])
        self.assertIn("normal_clean", info["extra_slices"])
        with open(P["out_dir"] / "model_dev_metrics.csv", encoding="utf-8") as fh:
            slices = {r["slice"] for r in csv.DictReader(fh)}
        self.assertIn("normal_suspect(flag_rate)", slices)
        cfg2 = dict(CFG, drop_suspect_normal_in_train=True)
        self.assertEqual(train_eval.run(cfg2, root, tag="_clean"), 0)
        info2 = json.loads((P["out_dir"] / "model_dev_run_clean.json").read_text(encoding="utf-8"))
        self.assertEqual(info2["suspect_share_train_normal"], 0.0)
        self.assertTrue(info2["drop_suspect_normal_in_train"])
        self.assertTrue((P["out_dir"] / "model_dev_metrics_clean.csv").exists())

    def test_length_bin_slices_respect_the_minimum_rows(self):
        root, P = self.fixture()
        self.assertEqual(train_eval.run(CFG, root), 0)
        with open(P["out_dir"] / "model_dev_metrics.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["slice"].startswith("len["):
                    self.assertGreaterEqual(int(r["n_rows"]), CFG["min_rows_slice"])

    def test_hash_mismatch_aborts(self):
        root, P = self.fixture()
        with open(P["split"], "a", encoding="utf-8") as fh:
            fh.write("extra:row,train,normal,sr_bh_2020,normal:sr_bh_2020:g0\n")
        self.assertEqual(train_eval.run(CFG, root), 2)

    def test_missing_inputs_abort(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(train_eval.run(CFG, Path(td)), 2)


if __name__ == "__main__":
    unittest.main()
