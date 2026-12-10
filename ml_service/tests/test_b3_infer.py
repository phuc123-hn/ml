"""Tests for the saved B3-like model (ml_service/model/b3_infer.py). unittest; sklearn/numpy only for parity tests."""
import json, math, random, shutil, sys, tempfile, unittest
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parents[1] / "model"
sys.path.insert(0, str(MODEL_DIR))
import b3_infer  # noqa: E402

ART = MODEL_DIR / "artifacts"
CARD = ART / "b3_dev.json"

try:
    import numpy as np
    from sklearn.feature_extraction.text import HashingVectorizer
    from sklearn.utils import murmurhash3_32
    HAVE_SK = True
except ImportError:
    HAVE_SK = False


class B3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = b3_infer.B3Model(CARD)

    def test_card_is_dev_and_unthresholded(self):
        c = self.m.card
        self.assertFalse(c["claimable"])
        self.assertIsNone(c["decision_threshold"])
        self.assertIn("DEV ONLY", c["status"])
        self.assertEqual(self.m.classes, ["normal", "sqli", "xss"])
        self.assertLessEqual(c["parity_check"]["max_abs_prob_diff"], c["parity_check"]["tolerance"])

    def test_probabilities_are_valid_and_result_is_advisory(self):
        for t in ["/", "/a?b=c", "/p?id=1' or '1'='1", "x" * 5000, "", "a", "  \t\n  ", "/ü?q=中文"]:
            p = self.m.predict_proba(t)
            self.assertAlmostEqual(sum(p.values()), 1.0, places=9)
            self.assertTrue(all(0.0 <= v <= 1.0 for v in p.values()))
        r = self.m.predict("/index.php?id=1' OR '1'='1")
        self.assertEqual(set(r), {"label", "scores", "model", "status", "claimable"})
        self.assertFalse(r["claimable"])

    def test_empty_and_one_char_inputs_use_only_the_intercept(self):
        s = self.m.intercept
        e = [math.exp(v - max(s)) for v in s]
        want = [v / sum(e) for v in e]
        for t in ["", "a"]:
            got = list(self.m.predict_proba(t).values())
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, places=12)

    def test_tampered_weights_are_refused(self):
        with tempfile.TemporaryDirectory() as td:
            for n in ("b3_dev.json", "b3_dev.bin"):
                shutil.copy(ART / n, td)
            b = bytearray((Path(td) / "b3_dev.bin").read_bytes()); b[1000] ^= 0xFF
            (Path(td) / "b3_dev.bin").write_bytes(bytes(b))
            with self.assertRaises(b3_infer.ModelError):
                b3_infer.B3Model(Path(td) / "b3_dev.json")

    def test_wrong_format_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            c = json.loads(CARD.read_text(encoding="utf-8")); c["format"] = "pickle"
            (Path(td) / "b3_dev.json").write_text(json.dumps(c), encoding="utf-8")
            with self.assertRaises(b3_infer.ModelError):
                b3_infer.B3Model(Path(td) / "b3_dev.json")

    def test_no_pickle_anywhere(self):
        src = (MODEL_DIR / "b3_infer.py").read_text(encoding="utf-8")
        for bad in ("import pickle", "import joblib", "import numpy", "import sklearn", "marshal"):
            self.assertNotIn(bad, src)
        self.assertEqual(sorted(p.suffix for p in ART.iterdir()), [".bin", ".json"])

    @unittest.skipUnless(HAVE_SK, "needs numpy and scikit-learn")
    def test_murmurhash_matches_sklearn(self):
        rng = random.Random(7)
        for _ in range(3000):
            s = "".join(rng.choice("abc /?=&'%<>()\\é中\n") for _ in range(rng.randint(0, 9))).encode()
            self.assertEqual(b3_infer.murmurhash3_32(s), murmurhash3_32(s, seed=0))

    @unittest.skipUnless(HAVE_SK, "needs numpy and scikit-learn")
    def test_decision_matches_sklearn_features_with_the_saved_weights(self):
        hv = HashingVectorizer(analyzer="char", ngram_range=(2, 5), n_features=self.m.nf,
                               alternate_sign=False, norm=None, lowercase=True)
        coef = np.array([list(c) for c in self.m.coef]); idf = np.array(list(self.m.idf))
        icpt = np.array(self.m.intercept)
        for t in ["/index.php?id=1' OR '1'='1", "/shop/list?page=12&id=deadbeef01", "q=<script>alert(1)</script>",
                  "/a  b\t\tc?x=%27%20or%201=1--", "/ü?q=中文"]:
            from urllib.parse import unquote
            tt = t.replace("+", " ")
            for _ in range(2):
                dd = unquote(tt)
                if dd == tt:
                    break
                tt = dd
            X = hv.transform([tt[: self.m.max_chars]]); d = X.data.copy()
            d = (1 + np.log(d)) * idf[X.indices]; d = d / np.linalg.norm(d)
            ref = coef[:, X.indices] @ d + icpt
            np.testing.assert_allclose(self.m.decision(t), ref, rtol=1e-9, atol=1e-9)


if __name__ == "__main__":
    unittest.main()
