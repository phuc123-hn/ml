"""Tests for the ML test interface (ml_service/web/server.py). Plain unittest, stdlib only."""
import csv
import http.client
import io
import json
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
sys.path.insert(0, str(WEB))
import server  # noqa: E402

CODE = "unit-test-access-code-0123456789"


class WebTests(unittest.TestCase):
    def start(self, code="", root=server.REPO_ROOT):
        srv = server.make_server("127.0.0.1", 0, root, code)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.port = srv.server_address[1]

    def req(self, method, path, body=None, headers=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        h = {"Content-Type": "application/json", **(headers or {})}
        conn.request(method, path, body=data, headers=h)
        resp = conn.getresponse()
        payload = resp.read()
        conn.close()
        try:
            parsed = json.loads(payload)
        except ValueError:
            parsed = None
        return resp.status, parsed, payload, resp

    def test_health_and_unknown_paths(self):
        self.start(CODE)
        status, data, _, _ = self.req("GET", "/health")
        self.assertEqual((status, data["status"], data["model"]), (200, "ok", "none"))
        self.assertEqual(self.req("GET", "/nope")[0], 404)
        self.assertEqual(self.req("POST", "/api/other", {})[0], 404)

    def test_page_is_safe_and_flags_the_gate(self):
        self.start("")
        _, _, plain, resp = self.req("GET", "/")
        self.assertIn(b"const NEEDS_CODE = false;", plain)
        self.start(CODE)
        _, _, gated, _ = self.req("GET", "/")
        self.assertIn(b"const NEEDS_CODE = true;", gated)
        for page in (plain, gated):
            self.assertIn(b"textContent", page)
            self.assertNotIn(b"innerHTML", page)
            self.assertNotIn(b"http://", page)
            self.assertNotIn(b"https://", page)
            self.assertNotIn(CODE.encode(), page)
            self.assertIn("Chưa có mô hình".encode(), page)
        self.assertEqual(resp.getheader("X-Frame-Options"), "DENY")
        self.assertEqual(resp.getheader("Cache-Control"), "no-store")

    def test_status_matches_the_committed_report_files(self):
        self.start("")
        status, data, _, _ = self.req("GET", "/api/status")
        self.assertEqual(status, 200)
        self.assertTrue(data["available"])
        with open(server.REPO_ROOT / server.REPORT_FILES["label_source"], newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        for label in ("normal", "sqli", "xss"):
            expected = sum(int(r["rows"]) for r in rows if r["label"] == label)
            shown = sum(int(r["rows"]) for r in data["label_source"] if r["label"] == label)
            self.assertEqual(shown, expected, label)
        self.assertTrue(any("brute_force" in t for t in data["limitations"]))

    def test_status_reports_missing_files_instead_of_inventing(self):
        with tempfile.TemporaryDirectory() as td:
            self.start("", root=Path(td))
            status, data, _, _ = self.req("GET", "/api/status")
            self.assertEqual(status, 200)
            self.assertFalse(data["available"])
            self.assertIn("label_source", data["missing"])

    def test_inspect_uses_the_pipeline_functions(self):
        self.start("")
        text = "/shop/list?page=12&id=deadbeef01&mail=someone.fake%40example.invalid"
        status, data, _, _ = self.req("POST", "/api/inspect", {"text": text})
        self.assertEqual(status, 200)
        decoded, _ = server.common.decode_input(text, server.MAX_INPUT_CHARS)
        self.assertEqual(data["decoded"], decoded)
        self.assertEqual(data["skeleton_fine"], server.common.skeleton(decoded))
        self.assertEqual(data["skeleton_coarse"], server.common.coarse_skeleton(decoded))
        self.assertEqual(data["group_mid"], server.common.short_hash(server.common.mid_skeleton(decoded)))
        self.assertIn("email", data["pii_like_patterns"])
        self.assertNotIn("label", data)
        self.assertNotIn("prediction", data)

    def test_inspect_truncates_and_validates(self):
        self.start("")
        status, data, _, _ = self.req("POST", "/api/inspect", {"text": "a" * 5000})
        self.assertEqual((status, data["truncated"], len(data["decoded"])), (200, True, server.MAX_INPUT_CHARS))
        self.assertEqual(self.req("POST", "/api/inspect", {"text": 5})[0], 400)
        self.assertEqual(self.req("POST", "/api/inspect", raw=b"not json")[0], 400)
        self.assertEqual(self.req("POST", "/api/inspect", raw=b"[1,2]")[0], 400)
        self.assertEqual(self.req("POST", "/api/inspect", raw=b"x" * (server.MAX_BODY + 1))[0], 413)

    def test_predict_is_not_implemented_and_says_why(self):
        self.start("")
        status, data, _, _ = self.req("POST", "/api/predict", {"text": "anything"})
        self.assertEqual(status, 501)
        self.assertEqual(data["error"], "model_not_available")
        self.assertIn("never block", data["detail"])

    def test_access_code_gate_and_throttle(self):
        self.start(CODE)
        self.assertEqual(self.req("GET", "/api/status")[0], 401)
        self.assertEqual(self.req("GET", "/api/status", headers={"X-Demo-Code": "wrong"})[0], 401)
        self.assertEqual(self.req("GET", "/api/status", headers={"X-Demo-Code": CODE})[0], 200)
        self.assertEqual(self.req("POST", "/api/inspect", {"text": "x"})[0], 401)
        codes = [self.req("GET", "/api/status", headers={"X-Demo-Code": "x%d" % i})[0] for i in range(22)]
        self.assertEqual(codes[-1], 429)
        self.assertEqual(self.req("GET", "/api/status", headers={"X-Demo-Code": CODE})[0], 429)
        self.assertEqual(self.req("GET", "/health")[0], 200)     # health stays open

    def test_global_rate_limit(self):
        old = server.MAX_REQUESTS_PER_MINUTE
        server.MAX_REQUESTS_PER_MINUTE = 5
        self.addCleanup(setattr, server, "MAX_REQUESTS_PER_MINUTE", old)
        self.start("")
        codes = [self.req("POST", "/api/inspect", {"text": "x"})[0] for _ in range(8)]
        self.assertEqual(codes[:5], [200] * 5)
        self.assertEqual(codes[5:], [429] * 3)

    def test_request_text_is_never_logged(self):
        self.start("")
        marker = "UNIQUE_MARKER_TEXT_9f3a"
        buf = io.StringIO()
        with redirect_stderr(buf):
            self.req("POST", "/api/inspect", {"text": marker})
            self.req("GET", "/api/status?q=" + marker)
        self.assertNotIn(marker, buf.getvalue())

    def test_public_mode_refuses_to_start_without_a_real_code(self):
        import os
        saved = {k: os.environ.get(k) for k in ("REQUIRE_ACCESS_CODE", "DEMO_ACCESS_CODE")}
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
                                 for k, v in saved.items()])
        os.environ["REQUIRE_ACCESS_CODE"] = "1"
        os.environ.pop("DEMO_ACCESS_CODE", None)
        buf = io.StringIO()
        with redirect_stderr(buf):
            self.assertEqual(server.main(["--port", "0"]), 2)
            os.environ["DEMO_ACCESS_CODE"] = "short"
            self.assertEqual(server.main(["--port", "0"]), 2)
        self.assertIn("Refusing to start", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
