"""Tests for the M1 pipeline, using small FAKE fixtures only (no real data)."""
import contextlib
import copy
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

PIPE = Path(__file__).resolve().parents[1] / "pipeline"
sys.path.insert(0, str(PIPE))
import common  # noqa: E402
import step1_ingest  # noqa: E402
import step2_audit  # noqa: E402
import step3_split  # noqa: E402

BASE_CFG = common.load_config(PIPE / "config_m1.json")
SRBH_HEADER = (
    "timestamp,src_ip,src_port,dst_ip,dst_port,request_http_method,request_http_request,"
    "request_http_protocol,request_user_agent,request_referer,request_host,request_origin,"
    "request_cookie,request_content_type,request_accept,request_accept_language,"
    "request_accept_encoding,request_do_not_track,request_connection,request_body,"
    "response_http_protocol,response_http_status_code,response_http_status_message,"
    "response_content_length"
).split(",") + [BASE_CFG["sources"]["sr_bh_2020"]["normal_column"]] + \
    BASE_CFG["sources"]["sr_bh_2020"]["attack_columns"]
WORDS = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india",
         "juliet", "kilo", "lima", "mike", "november", "oscar", "papa", "quebec", "romeo",
         "sierra", "tango", "uniform", "victor"]
SECRET_COOKIE = "FAKE_COOKIE_TOKEN_ABC123"
SECRET_BODY = "password=hunter2fake"


def srbh_row(path, method="GET", status="200", normal=0, attacks=()):
    row = {c: "" for c in SRBH_HEADER}
    row.update({"timestamp": "t", "src_ip": "10.9.9.9", "request_http_method": method,
                "request_http_request": path, "request_cookie": SECRET_COOKIE,
                "request_body": SECRET_BODY, "response_http_status_code": status})
    for c in SRBH_HEADER[24:]:
        row[c] = "0"
    if normal:
        row[BASE_CFG["sources"]["sr_bh_2020"]["normal_column"]] = "1"
    for a in attacks:
        row[a] = "1"
    return row


def write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header)
        w.writeheader()
        w.writerows(rows)


def build_fixture(root: Path, extra_srbh=(), extra_http=(), many_per_group=1):
    sq, other = "66 - SQL Injection", "126 - Path Traversal"
    rows = []
    for w in WORDS:
        for k in range(many_per_group):
            rows.append(srbh_row(f"/shop/{w}/list?page={k}", normal=1))
            rows.append(srbh_row(f"/x' union select {w} from t --{k}", attacks=[sq]))
    rows.append(srbh_row("/a/../../etc", attacks=[other]))                 # other class
    rows.append(srbh_row("/m", attacks=[sq, "242 - Code Injection"]))      # multi-label with sqli
    rows.append(srbh_row("/c", normal=1, attacks=[sq]))                    # normal+attack conflict
    rows.append(srbh_row("/none"))                                         # no label
    rows.extend(extra_srbh)
    write_csv(root / BASE_CFG["paths"]["raw_root"] / "sr_bh_2020/data_capec_multilabel.csv", SRBH_HEADER, rows)
    http = []
    for w in WORDS:
        http.append({"payload": f"hello {w}", "length": "9", "attack_type": "norm", "label": "norm"})
        http.append({"payload": f"x' or '{w}'='{w}", "length": "9", "attack_type": "sqli", "label": "anom"})
        http.append({"payload": f"<script>{w}(1)</script>", "length": "9", "attack_type": "xss", "label": "anom"})
    http.append({"payload": "; ls", "length": "4", "attack_type": "cmdi", "label": "anom"})
    http.append({"payload": "../x", "length": "4", "attack_type": "path-traversal", "label": "anom"})
    http.append({"payload": "oops", "length": "4", "attack_type": "norm", "label": "anom"})  # inconsistent
    http.extend(extra_http)
    write_csv(root / BASE_CFG["paths"]["raw_root"] / "httpparams/payload_full.csv",
              ["payload", "length", "attack_type", "label"], http)


NORMAL_T = ["/{w}", "/{w}/{w}", "/{w}/{w}/{w}", "/{w}?a=0", "/{w}?a=0&b=0", "/{w}.php?id=0",
            "/{w}/page/0", "/{w}/", "/{w}?q={w}", "/{w}/{w}.html", "/{w}/{w}?x=0&y=0&z=0", "/{w}?ver=0"]
SQLI_PAIRS = [("union", "select"), ("or", "sleep"), ("and", "benchmark"), ("order", "by"),
              ("union", "all"), ("and", "extractvalue"), ("or", "waitfor"), ("having", "count"),
              ("and", "ascii"), ("or", "char"), ("and", "substring"), ("or", "concat")]
XSS_PAIRS = [("script", "src"), ("img", "onerror"), ("svg", "onload"), ("body", "onload"),
             ("iframe", "src"), ("input", "onfocus"), ("details", "ontoggle"), ("video", "onerror"),
             ("audio", "onerror"), ("marquee", "onstart"), ("style", "onload"), ("link", "href")]


def build_fixture_coarse(root: Path):
    sq = "66 - SQL Injection"
    rows = []
    for w in WORDS:
        for pat in NORMAL_T:
            rows.append(srbh_row(pat.replace("{w}", w), normal=1))
        for a, b in SQLI_PAIRS:
            rows.append(srbh_row(f"/x' {a} {b} {w} --", attacks=[sq]))
    write_csv(root / BASE_CFG["paths"]["raw_root"] / "sr_bh_2020/data_capec_multilabel.csv", SRBH_HEADER, rows)
    http = []
    for w in WORDS:
        for tag, ev in XSS_PAIRS:
            http.append({"payload": f"<{tag} {ev}={w}>", "length": "9", "attack_type": "xss", "label": "anom"})
        http.append({"payload": f"{w}", "length": "9", "attack_type": "norm", "label": "norm"})
        http.append({"payload": f"{w}@{w}.com", "length": "9", "attack_type": "norm", "label": "norm"})
    write_csv(root / BASE_CFG["paths"]["raw_root"] / "httpparams/payload_full.csv",
              ["payload", "length", "attack_type", "label"], http)


def make_cfg(root: Path, level: str = "fine"):
    cfg = copy.deepcopy(BASE_CFG)
    cfg["split"]["group_level"] = level
    for name in ("sr_bh_2020", "httpparams"):
        sc = cfg["sources"][name]
        p = root / cfg["paths"]["raw_root"] / sc["path"]
        sc["expected_sha256"] = common.sha256_file(p)
        with open(p, newline="", encoding="utf-8") as fh:
            sc["expected_rows"] = sum(1 for _ in csv.DictReader(fh))
    cfg["split"]["max_rows_per_group"] = 300
    return cfg


def quiet(fn, *a, **k):
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        rc = fn(*a, **k)
    return rc, buf.getvalue() + err.getvalue()


class M1Tests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def ingest(self, cfg=None):
        cfg = cfg or make_cfg(self.root)
        return cfg, *quiet(step1_ingest.run, cfg, self.root)

    def records(self):
        path = self.root / "ml_service/data/interim/records.jsonl"
        return path.read_text(encoding="utf-8"), [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]

    def test_skeleton_masks_numbers_literals_hex(self):
        a = common.skeleton("/list?page=12&id=deadbeef01")
        b = common.skeleton("/list?page=99&id=0123456789ab")
        self.assertEqual(a, b)
        self.assertEqual(common.skeleton("' or 'ab'='ab"), common.skeleton("' or 'zz'='zz"))
        self.assertNotEqual(common.skeleton("select a"), common.skeleton("union a"))

    def test_ingest_never_copies_sensitive_fields_and_maps_labels(self):
        build_fixture(self.root)
        cfg, rc, _ = self.ingest()
        self.assertEqual(rc, 0)
        text, recs = self.records()
        self.assertNotIn(SECRET_COOKIE, text)
        self.assertNotIn(SECRET_BODY, text)
        self.assertNotIn("10.9.9.9", text)
        for r in recs:
            self.assertFalse(set(common.FORBIDDEN_FIELDS) & set(r))
        self.assertEqual({r["label"] for r in recs}, {"normal", "sqli", "xss"})
        summ = json.loads((self.root / "ml_service/reports/results/m1_ingest_summary.json").read_text())
        ex = summ["sources"]["sr_bh_2020"]["excluded"]
        self.assertEqual(ex["other_attack_class"], 1)
        self.assertEqual(ex["multi_label_with_sqli"], 1)
        self.assertEqual(ex["normal_and_attack_conflict"], 1)
        self.assertEqual(ex["no_label"], 1)
        hx = summ["sources"]["httpparams"]["excluded"]
        self.assertEqual(hx["out_of_scope_class"], 2)
        self.assertEqual(hx["label_inconsistent"], 1)

    def test_unknown_label_value_aborts(self):
        build_fixture(self.root, extra_http=[{"payload": "q", "length": "1", "attack_type": "weird", "label": "anom"}])
        _, rc, out = self.ingest()
        self.assertEqual(rc, 3)
        self.assertIn("weird", out)

    def test_checksum_mismatch_aborts(self):
        build_fixture(self.root)
        cfg = make_cfg(self.root)
        cfg["sources"]["httpparams"]["expected_sha256"] = "0" * 64
        rc, out = quiet(step1_ingest.main, ["--config", "x", "--root", str(self.root)]) if False else (None, "")
        with self.assertRaises(step1_ingest.IntegrityError):
            with contextlib.redirect_stdout(io.StringIO()):
                step1_ingest.run(cfg, self.root)

    def test_split_no_crossing_all_labels_deterministic(self):
        build_fixture(self.root)
        cfg, rc, _ = self.ingest()
        rc, out = quiet(step3_split.run, cfg, self.root)
        self.assertEqual(rc, 0, out)
        manifest = json.loads((self.root / "ml_service/data/processed/split_manifest.json").read_text())
        statuses = {c["check"]: c["status"] for c in manifest["checks"]}
        self.assertEqual(statuses["no group appears in more than one split"], "PASS")
        for lab in ("normal", "sqli", "xss"):
            self.assertEqual(statuses[f"label '{lab}' present in every split"], "PASS")
        self.assertEqual(statuses["label 'brute_force' present"], "PENDING")
        first = manifest["split_sha256"]
        quiet(step3_split.run, cfg, self.root)
        again = json.loads((self.root / "ml_service/data/processed/split_manifest.json").read_text())
        self.assertEqual(first, again["split_sha256"])

    def test_label_conflict_group_is_excluded(self):
        build_fixture(self.root, extra_http=[
            {"payload": "same thing", "length": "1", "attack_type": "norm", "label": "norm"},
            {"payload": "same thing", "length": "1", "attack_type": "xss", "label": "anom"}])
        cfg, rc, _ = self.ingest()
        quiet(step3_split.run, cfg, self.root)
        manifest = json.loads((self.root / "ml_service/data/processed/split_manifest.json").read_text())
        self.assertGreaterEqual(manifest["rows_excluded_label_conflict"], 2)
        with open(self.root / "ml_service/data/processed/split.csv", newline="", encoding="utf-8") as fh:
            ids = {row["record_id"] for row in csv.DictReader(fh)}
        recs = self.records()[1]
        bad = {r["record_id"] for r in recs if r["request_input"] == "same thing"}
        self.assertFalse(bad & ids)

    def test_group_cap_limits_rows(self):
        build_fixture(self.root, many_per_group=1)
        extra = [srbh_row(f"/shop/alpha/list?page={k}", normal=1) for k in range(50)]
        write_extra = extra  # same skeleton as /shop/alpha/list?page=0
        build_fixture(self.root, extra_srbh=write_extra)
        cfg, rc, _ = self.ingest()
        cfg["split"]["max_rows_per_group"] = 5
        quiet(step3_split.run, cfg, self.root)
        counts = {}
        with open(self.root / "ml_service/data/processed/split.csv", newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                counts[row["group_id"]] = counts.get(row["group_id"], 0) + 1
        self.assertTrue(counts)
        self.assertLessEqual(max(counts.values()), 5)

    def test_audit_counts_secret_patterns_without_printing_them(self):
        fake_email = "someone.fake@example.invalid"
        build_fixture(self.root, extra_srbh=[srbh_row(f"/contact?mail={fake_email}", normal=1)])
        cfg, rc, _ = self.ingest()
        rc, out = quiet(step2_audit.run, cfg, self.root)
        report = (self.root / "ml_service/reports/data_audit.md").read_text(encoding="utf-8")
        self.assertIn("C4", report)
        self.assertIn("**WARN**", report)
        self.assertNotIn(fake_email, report)
        self.assertNotIn(fake_email, out)
        self.assertIn("**PENDING**", report)   # brute_force has no data
        self.assertEqual(rc, 0)

    def test_coarse_skeleton_collapses_identifiers_but_keeps_structure(self):
        self.assertEqual(common.coarse_skeleton("/shop/alpha/list?page=3"),
                         common.coarse_skeleton("/shop/bravo/list?page=99"))
        self.assertNotEqual(common.coarse_skeleton("' union select a --"),
                            common.coarse_skeleton("' select a --"))
        self.assertEqual(common.coarse_skeleton("' or sleep(5) --"), common.coarse_skeleton("' or sleep(9) --"))
        self.assertEqual(common.coarse_skeleton("x' or 'ab'='ab"), common.coarse_skeleton("zz' or 'q1'='q1"))

    def test_coarse_level_has_fewer_groups_and_still_splits_cleanly(self):
        build_fixture_coarse(self.root)
        cfg = make_cfg(self.root, level="coarse")
        rc, _ = quiet(step1_ingest.run, cfg, self.root)
        self.assertEqual(rc, 0)
        recs = self.records()[1]
        for lab in ("normal", "sqli", "xss"):
            fine = {r["skel"] for r in recs if r["label"] == lab}
            coarse = {r["skel2"] for r in recs if r["label"] == lab}
            self.assertLess(len(coarse), len(fine), lab)
            self.assertGreaterEqual(len(coarse), 3, lab)
        rc, out = quiet(step3_split.run, cfg, self.root)
        self.assertEqual(rc, 0, out)
        manifest = json.loads((self.root / "ml_service/data/processed/split_manifest.json").read_text())
        self.assertEqual(manifest["group_level"], "coarse")
        statuses = {c["check"]: c["status"] for c in manifest["checks"]}
        self.assertEqual(statuses["no group appears in more than one split"], "PASS")
        for lab in ("normal", "sqli", "xss"):
            self.assertEqual(statuses[f"label '{lab}' present in every split"], "PASS")

    def test_mid_level_sits_between_fine_and_coarse(self):
        build_fixture_coarse(self.root)
        cfg = make_cfg(self.root, level="mid")
        quiet(step1_ingest.run, cfg, self.root)
        recs = self.records()[1]
        for lab in ("normal", "sqli"):
            fine = len({r["skel"] for r in recs if r["label"] == lab})
            mid = len({r["skel_mid"] for r in recs if r["label"] == lab})
            coarse = len({r["skel2"] for r in recs if r["label"] == lab})
            self.assertLessEqual(coarse, mid, lab)
            self.assertLess(mid, fine, lab)
        self.assertNotEqual(common.mid_skeleton("/blog/a?x=1"), common.mid_skeleton("/shop/a?x=1"))
        self.assertEqual(common.mid_skeleton("/blog/a?x=1"), common.mid_skeleton("/blog/b?x=7"))
        rc, out = quiet(step3_split.run, cfg, self.root)
        self.assertEqual(rc, 0, out)

    def test_audit_reports_conflict_pairs_and_group_levels(self):
        build_fixture(self.root, extra_http=[
            {"payload": "same thing", "length": "1", "attack_type": "norm", "label": "norm"},
            {"payload": "same thing", "length": "1", "attack_type": "xss", "label": "anom"}])
        cfg = make_cfg(self.root, level="fine")
        quiet(step1_ingest.run, cfg, self.root)
        quiet(step2_audit.run, cfg, self.root)
        report = (self.root / "ml_service/reports/data_audit.md").read_text(encoding="utf-8")
        self.assertIn("| normal+xss | httpparams | 1 | 2 |", report)
        self.assertIn("| Fine | Mid | Coarse |", report)
        self.assertTrue((self.root / "ml_service/reports/results/m1_conflicts.csv").exists())

    def test_accepted_alternative_row_count_is_not_flagged(self):
        build_fixture(self.root)
        cfg = make_cfg(self.root)
        sc = cfg["sources"]["httpparams"]
        sc["expected_rows_alt"] = [sc["expected_rows"]]
        sc["expected_rows"] = sc["expected_rows"] + 5
        rc, out = quiet(step1_ingest.run, cfg, self.root)
        self.assertNotIn("differs from expected", out)


if __name__ == "__main__":
    unittest.main()
