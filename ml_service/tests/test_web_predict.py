"""Tests for POST /api/predict with the saved B3 model (advisory, dev only). unittest, standard library only."""
import json, os, shutil, sys, tempfile, threading, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml_service" / "web"))
import server  # noqa: E402

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
ATTACK = "/products?id=1' OR '1'='1"
BENIGN = "/products?category=headphones&page=2"


class PredictTests(unittest.TestCase):
    def setUp(self):
        # isolate from whatever the shell has set: every test starts with both switches off
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("ML_WEB_MODEL", None)
        os.environ.pop("WEBGUARD_LOG", None)
        server._MODEL_CACHE.clear()
        self.addCleanup(server._MODEL_CACHE.clear)

    def start(self):
        srv = server.make_server("127.0.0.1", 0, REPO, "")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        return srv.server_address[1]

    def post(self, port, obj):
        req = urllib.request.Request("http://127.0.0.1:%d/api/predict" % port,
                                     data=json.dumps(obj).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with OPENER.open(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_model_is_off_by_default_and_answers_501(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ML_WEB_MODEL", None)
            status, data = self.post(self.start(), {"text": "anything"})
        self.assertEqual(status, 501)
        self.assertEqual(data["error"], "model_not_available")

    def test_enabled_model_returns_advisory_scores_only(self):
        with mock.patch.dict(os.environ, {"ML_WEB_MODEL": "1"}):
            port = self.start()
            s1, a = self.post(port, {"text": ATTACK})
            s2, b = self.post(port, {"text": BENIGN})
        self.assertEqual((s1, s2), (200, 200))
        self.assertEqual(a["label"], "sqli")
        self.assertEqual(b["label"], "normal")
        for d in (a, b):
            self.assertTrue(d["advisory"])
            self.assertFalse(d["claimable"])
            self.assertNotIn("block", d)
            self.assertAlmostEqual(sum(d["scores"].values()), 1.0, places=2)
            self.assertIn("DEV ONLY", d["status"])
        self.assertNotIn("OR '1'", json.dumps(a))        # the request is never echoed back

    def test_enabled_model_validates_input(self):
        with mock.patch.dict(os.environ, {"ML_WEB_MODEL": "1"}):
            port = self.start()
            self.assertEqual(self.post(port, {"text": 5})[0], 400)
            self.assertEqual(self.post(port, {})[0], 400)
            status, data = self.post(port, {"text": "a" * 5000})
        self.assertEqual(status, 200)

    def test_missing_or_tampered_weights_fall_back_to_501(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"ML_WEB_MODEL": "1"}):
            self.assertIsNone(server._load_model(td))                       # no files at all
            art = Path(td, "ml_service", "model", "artifacts"); art.mkdir(parents=True)
            for n in ("b3_dev.json", "b3_dev.bin"):
                shutil.copy(REPO / "ml_service/model/artifacts" / n, art)
            b = bytearray((art / "b3_dev.bin").read_bytes()); b[1000] ^= 0xFF
            (art / "b3_dev.bin").write_bytes(bytes(b))
            server._MODEL_CACHE.clear()
            self.assertIsNone(server._load_model(td))                       # SHA-256 mismatch is refused

    def test_wazuh_event_is_written_only_when_flagged_and_has_no_raw_text(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td, "events.jsonl")
            with mock.patch.dict(os.environ, {"ML_WEB_MODEL": "1", "WEBGUARD_LOG": str(log)}):
                port = self.start()
                self.post(port, {"text": BENIGN})                                       # benign: no line
                self.assertFalse(log.exists())
                self.post(port, {"text": ATTACK, "src_ip": "203.0.113.5",
                                 "guard_decision": "block", "guard_reason": "sqli_pattern"})
            lines = log.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 1)
            ev = json.loads(lines[0])
            self.assertEqual((ev["integration"], ev["wg_decision"], ev["srcip"]), ("webguard", "block", "203.0.113.5"))
            self.assertEqual(ev["wg_ml_label"], "sqli")
            self.assertNotIn("OR '1'", log.read_text(encoding="utf-8"))

    def test_no_event_file_when_logging_is_not_enabled(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"ML_WEB_MODEL": "1"}):
            os.environ.pop("WEBGUARD_LOG", None)
            cwd = os.getcwd(); os.chdir(td)
            try:
                self.post(self.start(), {"text": ATTACK, "guard_decision": "block"})
                self.assertFalse(Path(td, "logs").exists())
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
