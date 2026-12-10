"""ml_service/web/server.py - test interface for the ML track (Python standard library only).

What it shows:
  * M1 data-audit status, read from the report files committed in the repo (counts, not performance);
  * a request inspector: decoding, group skeletons and secret/PII-like pattern names for one input;
  * /api/predict, which answers 501: NO MODEL EXISTS YET (modules M3-M4). The model will be advisory
    only and never blocks (AGENTS rule 13).

Run locally:  python ml_service/web/server.py            (127.0.0.1:8000)
On Render:    python ml_service/web/server.py --host 0.0.0.0   (port from the PORT variable)
Optional env: DEMO_ACCESS_CODE (required header X-Demo-Code on /api/*);
              REQUIRE_ACCESS_CODE=1 refuses to start without a code of 16+ characters.
Request bodies are never logged or stored.
"""
from __future__ import annotations

import argparse
import csv
import hmac
import json
import os
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ml_service" / "pipeline"))
import common  # noqa: E402
sys.path.insert(0, str(REPO_ROOT / "ml_service" / "model"))
try:
    import guard_xss_hints  # optional: extra XSS hints, see guard_xss_hints.py
except Exception:
    guard_xss_hints = None

# ---- advisory B3 model (opt-in): added by apply_predict_patch.py -------------------------------------
_MODEL_CACHE = {}
_MODEL_LOCK = threading.Lock()
_DECISIONS = ("allow", "warn", "block")


def _load_model(root):
    """DEV ONLY advisory model. None (-> 501) when ML_WEB_MODEL != 1, files are missing, or weights are refused."""
    if os.environ.get("ML_WEB_MODEL") != "1":
        return None
    key = str(root)
    with _MODEL_LOCK:
        if key in _MODEL_CACHE:
            return _MODEL_CACHE[key]
        model = None
        try:
            mdir = Path(root) / "ml_service" / "model"
            card = mdir / "artifacts" / "b3_dev.json"
            if card.is_file():
                if str(mdir) not in sys.path:
                    sys.path.insert(0, str(mdir))
                import b3_infer
                model = b3_infer.B3Model(card, max_chars=MAX_INPUT_CHARS)
        except Exception as exc:  # tampered weights, wrong size, bad card ...
            print("model not loaded: " + type(exc).__name__, flush=True)
            model = None
        _MODEL_CACHE[key] = model
        return model


def _log_webguard_event(data, text, pred):
    """One JSON line for Wazuh when WEBGUARD_LOG is set. Never raises, never stores the raw request."""
    if not os.environ.get("WEBGUARD_LOG"):
        return
    try:
        import webguard_event
        decision = data.get("guard_decision")
        decision = decision if decision in _DECISIONS else "allow"
        ip = data.get("src_ip")
        ip = ip[:45] if isinstance(ip, str) else ""
        reason = data.get("guard_reason")
        reason = reason[:60] if isinstance(reason, str) else ""
        path, _, query = text.partition("?")
        if not path.startswith("/"):          # bare parameter string, no path
            path, query = "", text
        webguard_event.log_event(ip, "", path, query, guard_decision=decision,
                                 guard_reason=reason, ml_pred=pred)
    except Exception:
        pass
# -------------------------------------------------------------------------------------------------------

MAX_BODY = 8 * 1024
MAX_INPUT_CHARS = 2048
MAX_FAILED_PER_MINUTE = 20
MIN_CODE_LEN = 16               # enforced only when REQUIRE_ACCESS_CODE is set
MAX_REQUESTS_PER_MINUTE = 120   # global, so it cannot be dodged by spoofing a client address

REPORT_FILES = {
    "label_source": "ml_service/reports/results/m1_label_source.csv",
    "split_check": "ml_service/reports/results/m1_split_check.csv",
    "conflicts": "ml_service/reports/results/m1_conflicts.csv",
    "length_stats": "ml_service/reports/results/m1_length_stats.csv",
    "ingest": "ml_service/reports/results/m1_ingest_summary.json",
    "manifest": "ml_service/data/processed/split_manifest.json",
}

LIMITATIONS = [
    "Dữ liệu công khai (honeypot và công cụ sinh tấn công), không phải lưu lượng của hệ thống thật.",
    "xss chỉ có 532 dòng từ một nguồn: mọi tỉ lệ xss sau này sẽ có khoảng tin cậy rất rộng và vẫn lạc quan.",
    "brute_force chưa có dữ liệu (cần dữ liệu lab có cửa sổ thời gian).",
    "Một phần dòng bị loại vì cùng cấu trúc request nhưng khác nhãn: kết quả chỉ nói về request không mơ hồ.",
    "Nhãn normal của SR-BH có lẫn request tấn công (soát tay 157 dòng mẫu: đều là tấn công; nhóm LFI/RCE chưa soát), nên số dòng normal không phải toàn bộ lành tính.",
    "Nhóm tạo bằng heuristic; giảm chứ không loại bỏ hoàn toàn các dòng gần trùng giữa train và test.",
    "Các con số là số đếm. Chưa có mô hình, chưa có chỉ số hiệu năng nào.",
]


def _read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load_status(root: Path) -> dict:
    """Read the committed M1 report files. Missing files are reported, never invented."""
    missing = [name for name, rel in REPORT_FILES.items() if not (root / rel).is_file()]
    if missing:
        return {"available": False, "missing": missing}
    ingest = json.loads((root / REPORT_FILES["ingest"]).read_text(encoding="utf-8"))
    manifest = json.loads((root / REPORT_FILES["manifest"]).read_text(encoding="utf-8"))
    return {
        "available": True,
        "config_version": ingest.get("config_version"),
        "group_level": manifest.get("group_level"),
        "records_sha256": (ingest.get("records_sha256") or "")[:12],
        "rows_in_records": manifest.get("rows_in_records"),
        "rows_in_split": manifest.get("rows_in_split"),
        "rows_excluded_label_conflict": manifest.get("rows_excluded_label_conflict"),
        "rows_dropped_by_group_cap": manifest.get("rows_dropped_by_group_cap"),
        "label_source": _read_csv(root / REPORT_FILES["label_source"]),
        "split_check": _read_csv(root / REPORT_FILES["split_check"]),
        "conflicts": _read_csv(root / REPORT_FILES["conflicts"]),
        "length_stats": _read_csv(root / REPORT_FILES["length_stats"]),
        "sources": {n: {"rows_read": e["rows_read"], "kept": e["kept"], "license_status": e["license_status"]}
                    for n, e in ingest.get("sources", {}).items()},
        "limitations": LIMITATIONS,
    }


def inspect_request(text: str) -> dict:
    """Show how the pipeline sees one request. No label, no prediction."""
    decoded, truncated = common.decode_input(text, MAX_INPUT_CHARS)
    return {
        "input_length": len(text),
        "truncated": truncated,
        "decoded": decoded,
        "skeleton_fine": common.skeleton(decoded),
        "skeleton_mid": common.mid_skeleton(decoded),
        "skeleton_coarse": common.coarse_skeleton(decoded),
        "group_fine": common.short_hash(common.skeleton(decoded)),
        "group_mid": common.short_hash(common.mid_skeleton(decoded)),
        "group_coarse": common.short_hash(common.coarse_skeleton(decoded)),
        "pii_like_patterns": sorted(n for n, p in common.SECRET_PATTERNS.items() if p.search(decoded)),
        "xss_hints": guard_xss_hints.xss_hints(text) if guard_xss_hints else [],
        "note": "Chỉ mô tả cách pipeline nhìn request này. Không có nhãn hay dự đoán.",
    }


PAGE = """<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ML - thử một request</title>
<style>
  :root{--ink:#14302b;--soft:#4d6a63;--pine:#173a34;--pine2:#245148;--mint:#cfeadf;--card:#f6faf7;--line:#bcd3c9;
    --normal:#2e8b7a;--sqli:#d4553f;--xss:#6c5ce0;--c-normal:#4cc9b0;--c-sqli:#ff8a73;--c-xss:#a79cff;
    --aw:clamp(300px,21vw,420px);--lw:var(--aw);--rw:var(--aw)}
  *{box-sizing:border-box}
  html,body{height:100%;margin:0}
  body{font:15px/1.55 "Segoe UI",system-ui,sans-serif;color:var(--ink);
    background:linear-gradient(150deg,#c9e3d8 0%,#d5e2ee 55%,#e2daf0 100%)}
  .app{display:grid;grid-template-columns:var(--lw) minmax(0,1fr) var(--rw);height:100vh;transition:grid-template-columns .35s ease}
  .app.lc{--lw:0px} .app.rc{--rw:0px}
  aside{background:var(--pine);color:#d9efe7;overflow:hidden;min-width:0}
  aside .in{width:var(--aw);height:100%;overflow:auto;padding:20px 16px 40px;scrollbar-width:thin;scrollbar-color:#4a7a6e transparent}
  aside h2{margin:0 0 2px;font-size:1.05rem;color:#fff}
  aside .sub{margin:0 0 14px;color:#9cc2b6;font-size:.85rem}
  aside h3{margin:22px 0 8px;font-size:.92rem;color:var(--mint)}
  .mini{font-size:.8rem;color:#9cc2b6}
  .tiles{display:grid;grid-template-columns:1fr 1fr;gap:8px}
  .tile{background:var(--pine2);border-radius:10px;padding:8px 10px;border-left:4px solid #4cc9b0}
  .tile.w{border-left-color:#f2c14e}
  .tile b{display:block;font-size:1.1rem;color:#fff;font-variant-numeric:tabular-nums}
  .tile span{display:block;font-size:.78rem;color:#d9efe7;line-height:1.25}
  .tile i{display:block;font-style:normal;font-size:.72rem;color:#9cc2b6;line-height:1.25;margin-top:2px}
  .donutrow{display:flex;gap:14px;align-items:center}
  .donut{flex:none;width:92px;height:92px;border-radius:50%;position:relative;transition:transform .6s ease}
  .donut::after{content:"";position:absolute;inset:19px;border-radius:50%;background:var(--pine)}
  .legend{flex:1;font-size:.82rem}
  .legend div{display:flex;align-items:center;gap:6px;padding:2px 0}
  .legend .d{width:9px;height:9px;border-radius:50%;flex:none}
  .legend .r{margin-left:auto;font-variant-numeric:tabular-nums}
  .legend .p{width:48px;text-align:right;color:#9cc2b6;font-variant-numeric:tabular-nums}
  .tw{overflow-x:auto;scrollbar-width:thin}
  table{border-collapse:collapse;width:100%;font-size:.8rem}
  th,td{padding:5px 5px;text-align:left;border-bottom:1px solid #2c5a50;vertical-align:top}
  th{color:#9cc2b6;font-weight:600} th:not(:first-child),td.n{text-align:right;font-variant-numeric:tabular-nums}
  td.lab{font-weight:600} td .s{display:block;font-weight:400;font-size:.72rem;color:#9cc2b6}
  td.z{opacity:.45}
  .l-normal{color:var(--c-normal)}.l-sqli{color:var(--c-sqli)}.l-xss{color:var(--c-xss)}.l-brute_force{color:#e9d58a}
  details.grp{border-top:1px solid #2c5a50;padding:8px 0}
  details.grp summary{cursor:pointer;font-weight:600;color:var(--mint);padding:4px 0;list-style:none;display:flex;justify-content:space-between}
  details.grp summary::after{content:"+";color:#9cc2b6} details.grp[open] summary::after{content:"-"}
  details.grp summary::-webkit-details-marker{display:none}
  aside ul{margin:.5em 0;padding:0;list-style:none;font-size:.85rem}
  aside li{margin:0 0 8px;padding:6px 10px;border-left:3px solid #f2c14e;background:#1f4a42;border-radius:0 8px 8px 0}
  main{overflow:auto;padding:14px 22px 40px;min-width:0}
  .bar{display:flex;align-items:center;gap:10px;max-width:820px;margin:0 auto 6px}
  .bar h1{flex:1;margin:0;font-size:1.15rem;text-align:center}
  .tg{border:1px solid var(--line);background:#ffffffaa;color:var(--ink);border-radius:999px;padding:6px 13px;font:inherit;font-size:.85rem;cursor:pointer;transition:background .2s}
  .tg:hover{background:#fff}
  .tg[aria-expanded]::before{content:"◂ ";display:inline-block;transition:transform .3s}
  .tg.r[aria-expanded]::before{content:"▸ "}
  .tg[aria-expanded="false"]::before{transform:rotate(180deg)}
  .wrap{max-width:820px;margin:0 auto}
  .strip{display:flex;gap:10px;align-items:center;flex-wrap:wrap;background:#fbeeb9;border:1px solid #e3bd49;border-radius:10px;padding:7px 12px;font-size:.86rem;margin:6px 0 14px}
  .strip span:first-child{flex:1;min-width:200px}
  .pill{border-radius:999px;padding:2px 11px;font-size:.8rem;background:#e3eee9;color:var(--soft);white-space:nowrap}
  .pill.run{background:#fbeeb9;color:#6b5200}.pill.ok{background:#cdeee3;color:#14532d}.pill.err{background:#fde2dc;color:#8a2c1c}
  .strip .pill{background:#fff}
  .panel{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 18px;margin-bottom:16px;box-shadow:0 6px 24px #14302b14}
  .panel h2{margin:0 0 4px;font-size:1.1rem} .panel h3{margin:0 0 8px;font-size:.98rem}
  .panel p{margin:0 0 10px;color:var(--soft);font-size:.9rem}
  .codebox{display:flex;gap:8px;align-items:center;margin:0 0 10px}
  .codebox[hidden]{display:none}
  .codebox input{flex:1;padding:6px 10px;border:1px solid var(--line);border-radius:8px;font:inherit}
  textarea{width:100%;height:120px;padding:10px 12px;font:.92rem ui-monospace,Consolas,monospace;border:1.5px solid var(--line);border-radius:12px;background:#fff;color:var(--ink);resize:vertical;transition:border-color .2s,box-shadow .2s}
  textarea:focus{outline:none;border-color:var(--normal);box-shadow:0 0 0 3px #2e8b7a33}
  .tools{display:flex;gap:12px;align-items:center;justify-content:flex-end;font-size:.82rem;color:var(--soft);margin:4px 2px 0}
  .lnk{border:0;background:none;color:var(--normal);font:inherit;cursor:pointer;padding:0;text-decoration:underline}
  .groups{display:flex;flex-wrap:wrap;gap:8px 18px;margin:10px 0 14px}
  .g{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
  .gl{font-size:.78rem;color:var(--soft)}
  .chip{border:1px solid var(--line);background:#e8f3ee;border-radius:999px;padding:3px 11px;font:inherit;font-size:.82rem;cursor:pointer;color:var(--ink);transition:background .2s}
  .chip:hover{background:#d3eadf}
  .runrow{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
  .go{border:0;border-radius:12px;padding:10px 22px;font:inherit;font-weight:600;background:var(--pine);color:#fff;cursor:pointer;transition:background .2s,transform .1s}
  .go:hover{background:var(--pine2)} .go:active{transform:scale(.98)} .go:disabled{opacity:.6;cursor:wait}
  .kbd{font-size:.78rem;color:var(--soft)}
  #err{color:#b3261e;min-height:1.2em;margin:8px 0 0;font-size:.9rem} #hint{color:var(--soft);font-size:.82rem;margin-top:4px}
  .fade{animation:fade .35s ease both} @keyframes fade{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
  .verdict{border-left:6px solid var(--normal)} .verdict.sqli{border-left-color:var(--sqli)} .verdict.xss{border-left-color:var(--xss)} .verdict.normal{border-left-color:#e3a72f}
  .vh{display:flex;justify-content:space-between;align-items:baseline;gap:10px;margin-bottom:10px}
  .big{font-size:1.4rem;font-weight:700} .rid{font-size:.8rem;color:var(--soft)}
  .row{display:grid;grid-template-columns:64px 1fr 52px;align-items:center;gap:10px;margin:6px 0;font-size:.9rem}
  .track{height:12px;border-radius:999px;background:#dce9e3;overflow:hidden}
  .fill{height:100%;width:0;border-radius:999px;transition:width .7s cubic-bezier(.2,.7,.2,1)}
  .fill.normal{background:var(--normal)}.fill.sqli{background:var(--sqli)}.fill.xss{background:var(--xss)}
  .pct{text-align:right;font-variant-numeric:tabular-nums}
  .foot{margin:10px 0 0;font-size:.8rem;color:var(--soft)}
  .notice{background:#fbeeb9;border-radius:10px;padding:10px 12px}
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  .panel ul{margin:0;padding-left:1.1em;font-size:.88rem} .panel li{margin:0 0 6px}
  dl{display:grid;grid-template-columns:112px 1fr;gap:6px 12px;margin:0;font-size:.88rem}
  dt{color:var(--soft)} dd{margin:0;font:.84rem ui-monospace,Consolas,monospace;word-break:break-all}
  dd.t{font:.88rem "Segoe UI",system-ui,sans-serif}
  .tag{display:inline-block;background:#fde2dc;color:#8a2c1c;border-radius:999px;padding:1px 9px;margin-right:6px;font:.8rem "Segoe UI",sans-serif}
  details.more summary{cursor:pointer;font-weight:600;font-size:.95rem} details.more dl{margin-top:10px}
  .hist{display:flex;flex-direction:column;gap:6px}
  .hi{display:grid;grid-template-columns:34px 78px 1fr auto;gap:10px;align-items:center;text-align:left;border:1px solid var(--line);background:#fff;border-radius:10px;padding:6px 10px;font:inherit;font-size:.85rem;cursor:pointer;transition:background .2s}
  .hi:hover{background:#eef6f2}
  .hi .q{font:.82rem ui-monospace,Consolas,monospace;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hi .lb{font-weight:600}.hi .lb.normal{color:var(--normal)}.hi .lb.sqli{color:var(--sqli)}.hi .lb.xss{color:var(--xss)}
  .badge{display:inline-block;border-radius:999px;padding:1px 10px;font-size:.78rem;background:#e3eee9;color:var(--soft)}
  .badge.on{background:#cdeee3;color:#14532d}.badge.off{background:#e6e2fa;color:#4a3fb0}
  .badge.lg{background:#2c5a50;color:#9cc2b6;margin-left:8px;font-weight:400}
  .kvs{display:grid;gap:8px}.kv{display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:.88rem;background:#fff;border:1px solid var(--line);border-radius:10px;padding:6px 10px}
  .kv .k{color:var(--soft);white-space:nowrap} code.sk{font:.8rem ui-monospace,Consolas,monospace;word-break:break-all;text-align:right}
  .mt{display:grid;grid-template-columns:1fr 1fr;gap:8px}.m{background:#fff;border:1px solid var(--line);border-radius:10px;padding:6px 10px}
  .m span{display:block;font-size:.74rem;color:var(--soft)}.m b{font-size:.92rem;word-break:break-word}
  .notes{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:12px}
  .note{background:#e6e2fa;border-radius:10px;padding:8px 12px;font-size:.8rem;color:#352f78}.note b{display:block;color:#4a3fb0;font-size:.85rem}
  .bars{display:grid;gap:8px}.br{display:grid;grid-template-columns:70px 1fr 54px;gap:8px;align-items:center;font-size:.8rem}
  .bn{font-weight:600;line-height:1.2}.bn .s{display:block;font-weight:400;font-size:.7rem;color:#9cc2b6}
  .bt{height:10px;border-radius:999px;background:#2c5a50;overflow:hidden}.bt.seg{display:flex}
  .bf{height:100%;width:0;border-radius:999px;transition:width .7s cubic-bezier(.2,.7,.2,1)}
  .bv{text-align:right;font-variant-numeric:tabular-nums}
  .br .stack{margin:0;height:10px}
  .stack{display:flex;height:14px;border-radius:999px;overflow:hidden;background:#2c5a50;margin:10px 0 8px}
  .sg{flex:none;height:100%;width:0;transition:width .7s cubic-bezier(.2,.7,.2,1)}
  .lgd{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:.78rem}.lgd span{display:flex;align-items:center;gap:5px}
  .lgd i{width:9px;height:9px;border-radius:3px;display:inline-block}
  .total{display:flex;align-items:baseline;gap:8px}.total b{font-size:1.6rem;color:#fff;font-variant-numeric:tabular-nums}
  .cfg{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}.cfg span{background:#1f4a42;border-radius:999px;padding:1px 10px;font-size:.74rem;color:#9cc2b6}
  .heat{display:grid;gap:5px;font-size:.78rem}.hh{color:#9cc2b6;text-align:right;font-size:.72rem;align-self:end}.hl{font-weight:600;align-self:center}
  .hc{border-radius:8px;padding:7px 8px;text-align:right;font-variant-numeric:tabular-nums;color:#fff}
  .lim{border-radius:10px;background:#1f4a42;padding:8px 12px;margin-bottom:8px;border-left:4px solid #f2c14e}.lim.high{border-left-color:#ff8a73}
  .lim b{display:block;font-size:.86rem;color:#fff}.lim span{font-size:.78rem;color:#9cc2b6}
  a{color:var(--sqli)}
  @media (max-width:900px){
    .app{display:block}
    aside{position:fixed;top:0;bottom:0;z-index:5;width:min(88vw,400px);transition:transform .35s ease}
    aside.left{left:0} aside.right{right:0}
    .app.lc aside.left{transform:translateX(-100%)} .app.rc aside.right{transform:translateX(100%)}
    aside .in{width:100%} main{height:100vh}
  }
  @media (max-width:700px){.grid2,.notes{grid-template-columns:1fr}.hi{grid-template-columns:30px 1fr auto}.hi .lb{display:none}}
  @media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
</style>
</head>
<body>
<div class="app" id="app">
  <aside class="left"><div class="in">
    <h2>Dữ liệu</h2>
    <p class="sub">Số đếm, chưa phải hiệu năng.</p>
    <div id="status-l" class="mini">Đang tải...</div>
  </div></aside>

  <main>
    <div class="bar">
      <button type="button" class="tg" id="tl" aria-expanded="true">Dữ liệu</button>
      <h1>Thử một request</h1>
      <button type="button" class="tg r" id="tr" aria-expanded="true">Lưu ý</button>
    </div>
    <div class="wrap">
      <div class="strip">
        <span>Bản thử nghiệm: điểm chỉ để tham khảo, không bao giờ tự chặn.</span>
        <span class="pill" id="mpill">Mô hình: chưa chạy thử</span>
      </div>

      <div class="panel">
        <div class="codebox" id="codebox" hidden>
          <input id="code" type="password" autocomplete="off" placeholder="Mã truy cập">
          <button type="button" class="tg" id="load">Tải số liệu</button>
        </div>
        <h2>Dán request cần xem</h2>
        <p>Đường dẫn, tham số hoặc HTTP thô. Chỉ dùng dữ liệu giả.</p>
        <textarea id="text" maxlength="2048" spellcheck="false" placeholder="/search?q=..."></textarea>
        <div class="tools"><span id="count">0 / 2048</span>
          <button type="button" class="lnk" id="copy">Sao chép</button>
          <button type="button" class="lnk" id="clear">Xóa</button></div>
        <div class="groups" id="groups"></div>
        <div class="runrow">
          <button type="button" class="go" id="go">Kiểm tra</button>
          <span class="pill" id="state">Sẵn sàng</span>
          <span class="kbd">Ctrl + Enter</span>
        </div>
        <div id="err"></div><div id="hint"></div>
      </div>

      <div id="result"></div>
      <div id="hist"></div>
      <p class="mini" style="color:var(--soft)">Dịch vụ: <a href="/health">/health</a></p>
    </div>
  </main>

  <aside class="right"><div class="in">
    <h2>Lưu ý khi đọc kết quả</h2>
    <p class="sub">Giới hạn và chất lượng dữ liệu.</p>
    <div id="status-r" class="mini">Đang tải...</div>
  </div></aside>
</div>
<script>
  const NEEDS_CODE = {{NEEDS_CODE}};
  const $ = id => document.getElementById(id);
  const NL = String.fromCharCode(10);
  const app = $('app'), err = $('err');
  if (NEEDS_CODE) $('codebox').hidden = false;

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function headers() {
    const h = {'Content-Type': 'application/json'};
    if (NEEDS_CODE) h['X-Demo-Code'] = $('code').value;
    return h;
  }
  async function call(path, method, body) {
    const res = await fetch(path, {method, headers: headers(), body: body ? JSON.stringify(body) : undefined});
    let data = {}; try { data = await res.json(); } catch (e) {}
    if (res.status === 401) err.textContent = 'Mã truy cập sai hoặc thiếu.';
    else if (res.status === 429) err.textContent = 'Quá nhiều yêu cầu. Đợi một lúc rồi thử lại.';
    return {res, data};
  }
  function fmt(v) { return /^[0-9]+$/.test(String(v)) ? Number(v).toLocaleString('vi-VN') : String(v); }

  // thanh bên
  function wire(btn, cls) { btn.onclick = () => btn.setAttribute('aria-expanded', String(!app.classList.toggle(cls))); }
  wire($('tl'), 'lc'); wire($('tr'), 'rc');
  if (window.matchMedia('(max-width:900px)').matches) {
    app.classList.add('lc', 'rc');
    $('tl').setAttribute('aria-expanded', 'false'); $('tr').setAttribute('aria-expanded', 'false');
  }

  // bảng gọn: mỗi ô là chữ hoặc {t, s (dòng phụ), c (class), title}
  function mk(heads, rows) {
    const w = el('div', 'tw'), t = el('table'), h = t.insertRow();
    heads.forEach(x => h.appendChild(el('th', '', x)));
    rows.forEach(r => {
      const tr = t.insertRow();
      r.forEach((c, i) => {
        if (typeof c !== 'object') c = {t: c};
        const td = tr.insertCell();
        td.textContent = fmt(c.t);
        td.className = c.c || (i > 0 ? 'n' : '');
        if (c.title) td.title = c.title;
        if (c.s) td.appendChild(el('span', 's', c.s));
      });
    });
    w.appendChild(t);
    return w;
  }
  function lab(l, sub) { return {t: l, c: 'lab l-' + l, s: sub}; }
  function tile(k, v, hint, warn) {
    const t = el('div', 'tile' + (warn ? ' w' : ''));
    t.appendChild(el('b', '', fmt(v))); t.appendChild(el('span', '', k)); t.appendChild(el('i', '', hint));
    return t;
  }
  function h3(box, text) { box.appendChild(el('h3', '', text)); }
  function group(title, node, open) {
    const d = el('details', 'grp'); if (open) d.open = true;
    d.appendChild(el('summary', '', title)); d.appendChild(node);
    return d;
  }
  const COL = {normal: 'var(--c-normal)', sqli: 'var(--c-sqli)', xss: 'var(--c-xss)'};
  const col = l => COL[l] || '#e9d58a';
  const lg10 = v => Math.log10(v + 1);
  function grow() { requestAnimationFrame(() => requestAnimationFrame(() =>
    document.querySelectorAll('[data-w]').forEach(n => { n.style.width = n.dataset.w; }))); }
  function legend(items) {
    const box = el('div', 'lgd');
    items.forEach(i => {
      const s = el('span'), d = el('i');
      d.style.background = i.color; if (i.opacity) d.style.opacity = i.opacity;
      s.appendChild(d); s.appendChild(document.createTextNode(i.label));
      if (i.title) s.title = i.title;
      box.appendChild(s);
    });
    return box;
  }
  function stack(parts) {
    const sum = parts.reduce((a, p) => a + p.value, 0) || 1, bar = el('div', 'stack');
    parts.forEach(p => {
      const s = el('div', 'sg'); s.style.background = p.color; if (p.opacity) s.style.opacity = p.opacity;
      s.dataset.w = (p.value / sum * 100) + '%'; s.title = p.label + ': ' + fmt(p.value); bar.appendChild(s);
    });
    return bar;
  }
  function bars(items, log) {
    const f = v => log ? lg10(v) : v, max = Math.max.apply(null, items.map(i => f(i.value))) || 1, box = el('div', 'bars');
    items.forEach(i => {
      const row = el('div', 'br'), nm = el('span', 'bn l-' + i.label, i.label), tr = el('div', 'bt'), fl = el('div', 'bf');
      if (i.sub) nm.appendChild(el('span', 's', i.sub));
      fl.style.background = i.color; fl.dataset.w = Math.max(f(i.value) / max * 100, i.value > 0 ? 2.5 : 0) + '%';
      tr.appendChild(fl); row.appendChild(nm); row.appendChild(tr); row.appendChild(el('span', 'bv', fmt(i.value)));
      if (i.title) row.title = i.title; box.appendChild(row);
    });
    return box;
  }
  function head(box, text, badge, tip) {
    const h = el('h3', '', text);
    if (badge) { const b = el('span', 'badge lg', badge); b.title = tip || ''; h.appendChild(b); }
    box.appendChild(h);
  }
  const LIM = [
    ['honeypot', 'Dữ liệu công khai', 'Không phải lưu lượng hệ thống thật', ''],
    ['xss chỉ có', 'xss rất ít', '532 dòng, một nguồn', 'high'],
    ['brute_force', 'Chưa có brute_force', 'Cần dữ liệu có cửa sổ thời gian', 'high'],
    ['khác nhãn', 'Có dòng bị loại', 'Chỉ nói về request không mơ hồ', ''],
    ['SR-BH', 'normal lẫn tấn công', 'Soát tay 157 dòng: đều là tấn công', 'high'],
    ['heuristic', 'Nhóm tạo bằng heuristic', 'Vẫn có thể gần trùng train và test', ''],
    ['số đếm', 'Chưa đo hiệu năng', 'Mới chỉ là số đếm', '']
  ];
  function limCard(t) {
    const m = LIM.find(x => t.indexOf(x[0]) >= 0), c = el('div', 'lim' + (m && m[3] ? ' high' : ''));
    c.title = t;
    if (m) { c.appendChild(el('b', '', m[1])); c.appendChild(el('span', '', m[2])); } else c.appendChild(el('span', '', t));
    return c;
  }

  async function loadStatus() {
    const L = $('status-l'), R = $('status-r'); L.textContent = ''; R.textContent = ''; err.textContent = '';
    const {res, data} = await call('/api/status', 'GET');
    if (!res.ok) { L.textContent = 'Không tải được số liệu.'; return; }
    if (!data.available) { L.textContent = 'Thiếu file báo cáo: ' + data.missing.join(', '); return; }

    const tot = el('div', 'total');
    tot.appendChild(el('b', '', fmt(data.rows_in_records))); tot.appendChild(el('span', '', 'bản ghi sau khi nhập'));
    L.appendChild(tot);
    const flow = [
      {label: 'giữ lại', value: Number(data.rows_in_split), color: '#4cc9b0', title: 'Giữ lại để chia train, val, test'},
      {label: 'bị loại', value: Number(data.rows_excluded_label_conflict), color: '#f2c14e', title: 'Cùng cấu trúc request nhưng khác nhãn'},
      {label: 'bị cắt', value: Number(data.rows_dropped_by_group_cap), color: '#ff8a73', title: 'Vượt giới hạn dòng mỗi nhóm'}];
    L.appendChild(stack(flow.map(f => ({label: f.title, value: f.value, color: f.color}))));
    L.appendChild(legend(flow.map(f => ({label: f.label + ' ' + fmt(f.value), color: f.color, title: f.title}))));
    const cfg = el('div', 'cfg');
    [data.config_version, 'nhóm ' + data.group_level, 'sha ' + data.records_sha256 + '...'].forEach(t => cfg.appendChild(el('span', '', t)));
    L.appendChild(cfg);

    const totals = {};
    data.label_source.forEach(r => { totals[r.label] = (totals[r.label] || 0) + Number(r.rows); });
    head(L, 'Phân bố nhãn', 'thang log', 'Thang logarit để nhóm nhỏ như xss vẫn nhìn thấy. Con số bên phải là số dòng thật.');
    L.appendChild(bars(Object.keys(totals).sort((a, b) => totals[b] - totals[a]).map(k => ({label: k, value: totals[k], color: col(k)})), true));

    head(L, 'Chia train, val, test');
    L.appendChild(legend([{label: 'train', color: '#d9efe7'}, {label: 'val', color: '#d9efe7', opacity: .6}, {label: 'test', color: '#d9efe7', opacity: .3}]));
    const labels = []; data.split_check.forEach(r => { if (labels.indexOf(r.label) < 0) labels.push(r.label); });
    const sp = el('div', 'bars'); sp.style.marginTop = '8px';
    labels.forEach(l => {
      const vals = ['train', 'val', 'test'].map(s => { const r = data.split_check.find(x => x.label === l && x.split === s); return r ? Number(r.rows) : 0; });
      const total = vals.reduce((a, b) => a + b, 0), row = el('div', 'br'), nm = el('span', 'bn l-' + l, l);
      row.appendChild(nm);
      if (!total) { row.appendChild(el('span', 'mini', 'chưa có dữ liệu')); row.appendChild(el('span', 'bv', '0')); }
      else {
        const st = stack(vals.map((v, i) => ({label: ['train', 'val', 'test'][i], value: v, color: col(l), opacity: [1, .6, .3][i]})));
        row.appendChild(st); row.appendChild(el('span', 'bv', fmt(total)));
      }
      sp.appendChild(row);
    });
    L.appendChild(sp);

    head(L, 'Theo nguồn');
    const srcs = [], labs = [];
    data.label_source.forEach(r => { if (srcs.indexOf(r.source) < 0) srcs.push(r.source); if (labs.indexOf(r.label) < 0) labs.push(r.label); });
    const maxv = Math.max.apply(null, data.label_source.map(r => lg10(Number(r.rows)))) || 1;
    const heat = el('div', 'heat'); heat.style.gridTemplateColumns = '62px repeat(' + srcs.length + ',1fr)';
    heat.appendChild(el('span'));
    srcs.forEach(s => heat.appendChild(el('span', 'hh', s)));
    labs.forEach(l => {
      heat.appendChild(el('span', 'hl l-' + l, l));
      srcs.forEach(s => {
        const r = data.label_source.find(x => x.label === l && x.source === s);
        const c = el('span', 'hc', r ? fmt(r.rows) : '-');
        if (r) { c.style.background = 'color-mix(in srgb,' + col(l) + ' ' + Math.round(18 + lg10(Number(r.rows)) / maxv * 52) + '%, transparent)';
          c.title = r.fine_groups + ' nhóm mịn, ' + r.mid_groups + ' nhóm vừa, ' + r.coarse_groups + ' nhóm thô'; }
        heat.appendChild(c);
      });
    });
    L.appendChild(heat);

    const lim = el('div'); data.limitations.forEach(t => lim.appendChild(limCard(t)));
    R.appendChild(group('Giới hạn của dữ liệu', lim, true));

    const cb = el('div');
    cb.appendChild(bars(data.conflicts.map(r => ({label: r.sources, sub: r.labels, value: Number(r.rows), color: '#f2c14e',
      title: r.groups + ' nhóm, mức ' + r.level})), true));
    cb.appendChild(el('p', 'mini', 'Thang log. Rê chuột để xem số nhóm.'));
    R.appendChild(group('Nhóm xung đột nhãn (đã loại)', cb, true));

    const gmax = Math.max.apply(null, data.length_stats.map(r => Number(r.max))) || 1, lb = el('div', 'bars');
    data.length_stats.forEach(r => {
      const row = el('div', 'br'), nm = el('span', 'bn l-' + r.label, r.label), tr = el('div', 'bt seg');
      nm.appendChild(el('span', 's', fmt(r.n) + ' dòng'));
      const cuts = [Number(r.p50), Number(r.p95) - Number(r.p50), Number(r.max) - Number(r.p95)];
      cuts.forEach((v, i) => {
        const s = el('div', 'bf'); s.style.background = col(r.label); s.style.opacity = [1, .6, .3][i]; s.style.borderRadius = '0';
        s.style.flex = 'none'; s.dataset.w = (Math.max(v, 0) / gmax * 100) + '%'; tr.appendChild(s);
      });
      row.appendChild(nm); row.appendChild(tr); row.appendChild(el('span', 'bv', fmt(r.max)));
      row.title = 'min ' + r.min + ', p50 ' + r.p50 + ', p95 ' + r.p95 + ', max ' + r.max; lb.appendChild(row);
    });
    const lw = el('div'); lw.appendChild(lb);
    const lgn = legend([{label: 'đến p50', color: '#d9efe7'}, {label: 'đến p95', color: '#d9efe7', opacity: .6}, {label: 'đến max', color: '#d9efe7', opacity: .3}]);
    lgn.style.marginTop = '8px'; lw.appendChild(lgn);
    R.appendChild(group('Độ dài request (ký tự)', lw, true));
    grow();
  }
  $('load').onclick = loadStatus;

  // ô nhập
  const TA = $('text');
  const SAMPLES = [
    ['Bình thường', [['Request thường', '/products?category=headphones&page=2'],
      ['HTTP thô', ['GET /search?q=tai+nghe HTTP/1.1', 'Host: localhost', 'User-Agent: Mozilla/5.0', 'Accept: text/html'].join(NL)]]],
    ['Injection', [['SQL injection', "/products?id=1' OR '1'='1"]]],
    ['Phía trình duyệt', [['XSS', '/profile?name=<img src=x onerror=alert(1)>']]],
    ['Né tránh', [['Mã hóa URL', '/search?q=%27%20or%201%3D1--'],
      ['Mã hóa hai lớp', '/search?q=%253Cimg%2520src%253Dx%2520onerror%253Dalert(1)%253E']]]
  ];
  SAMPLES.forEach(([title, items]) => {
    const g = el('div', 'g'); g.appendChild(el('span', 'gl', title));
    items.forEach(([name, text]) => {
      const b = el('button', 'chip', name); b.type = 'button';
      b.onclick = () => { TA.value = text; count(); TA.focus(); };
      g.appendChild(b);
    });
    $('groups').appendChild(g);
  });
  function count() { $('count').textContent = TA.value.length + ' / 2048'; }
  TA.oninput = count;
  $('clear').onclick = () => { TA.value = ''; count(); $('hint').textContent = ''; err.textContent = ''; TA.focus(); };
  $('copy').onclick = async () => {
    try { await navigator.clipboard.writeText(TA.value); $('hint').textContent = 'Đã sao chép.'; }
    catch (e) { TA.select(); $('hint').textContent = 'Không sao chép tự động được, đã chọn sẵn nội dung để bạn bấm Ctrl+C.'; }
  };
  TA.onkeydown = e => { if (e.ctrlKey && e.key === 'Enter') run(); };

  const REQLINE = new RegExp('^(GET|POST|PUT|DELETE|HEAD|OPTIONS|PATCH) +([^ ]+) +HTTP/[0-9.]+$', 'i');
  function extract(raw) {
    const m = REQLINE.exec(raw.split(NL)[0].trim());
    if (!m) return {text: raw, note: ''};
    return {text: m[2], note: 'Chỉ dùng dòng đầu: ' + m[2] + '. Header và body chưa được phân tích.'};
  }

  function setState(kind, text) { const s = $('state'); s.className = 'pill ' + kind; s.textContent = text; }
  function setModel(ok, text) { const p = $('mpill'); p.className = 'pill'; p.textContent = text; }

  // kết quả
  const NAMES = {normal: 'Chưa thấy dấu hiệu trong 3 nhóm đã biết', sqli: 'Giống SQL injection', xss: 'Giống XSS'};
  const HIST = []; let seq = 0;

  function card(title) { const c = el('div', 'panel'); c.appendChild(el('h3', '', title)); return c; }
  function kv(dl, k, v, cls) { dl.appendChild(el('dt', '', k)); dl.appendChild(el('dd', cls || '', v)); }

  function showResult(a, b, ms, text, id) {
    const box = $('result'); box.textContent = '';
    const d = a.data, ok = b.res.ok;
    const top = el('div', 'panel fade' + (ok ? ' verdict ' + b.data.label : ''));
    const vh = el('div', 'vh');
    vh.appendChild(el('div', 'big', ok ? (NAMES[b.data.label] || b.data.label) : 'Mô hình'));
    vh.appendChild(el('div', 'rid', 'Lần thử #' + id));
    top.appendChild(vh);
    if (b.res.status === 501) {
      top.appendChild(el('div', 'notice', 'Chưa có mô hình nào được bật. Chạy server với ML_WEB_MODEL=1 và có sẵn file trong ml_service/model/artifacts để dùng. Phần pipeline vẫn hoạt động.'));
    } else if (!ok) {
      top.appendChild(el('div', 'notice', 'Không lấy được dự đoán (mã ' + b.res.status + ').'));
    } else {
      const fills = [];
      Object.keys(b.data.scores).forEach(k => {
        const row = el('div', 'row'), track = el('div', 'track'), fill = el('div', 'fill ' + k);
        row.appendChild(el('span', '', k)); track.appendChild(fill); row.appendChild(track);
        row.appendChild(el('span', 'pct', b.data.scores[k].toFixed(3)));
        top.appendChild(row); fills.push([fill, b.data.scores[k]]);
      });
      if (b.data.label === 'normal' && (d.xss_hints || []).length)
        top.appendChild(el('div', 'notice', 'Mô hình chưa thấy tấn công, nhưng bộ nhận diện bổ sung thấy dấu hiệu XSS: ' + d.xss_hints.join(', ') + '.'));
      const nb = el('div', 'notes');
      [['Chưa hiệu chuẩn', 'Không đọc điểm là xác suất thật.'], ['Chỉ biết 3 nhóm', 'Path traversal hay command injection có thể bị xếp normal.']].forEach(([h, t]) => {
        const n = el('div', 'note'); n.appendChild(el('b', '', h)); n.appendChild(el('span', '', t)); nb.appendChild(n);
      });
      top.appendChild(nb);
      requestAnimationFrame(() => requestAnimationFrame(() => fills.forEach(([f, v]) => { f.style.width = (v * 100) + '%'; })));
    }
    box.appendChild(top);

    const g2 = el('div', 'grid2');
    function badge(t, cls, tip) { const s = el('span', 'badge' + (cls ? ' ' + cls : ''), t); if (tip) s.title = tip; return s; }
    function kvrow(parent, k, node) { const r = el('div', 'kv'); r.appendChild(el('span', 'k', k)); r.appendChild(node); parent.appendChild(r); }
    const ev = card('Tín hiệu từ pipeline'), kvs = el('div', 'kvs');
    const dec = d.decoded !== text;
    kvrow(kvs, 'Giải mã URL', badge(dec ? 'Có' : 'Không', dec ? 'on' : '', 'Chuỗi sau giải mã ' + (dec ? 'khác' : 'giống') + ' chuỗi nhập'));
    kvrow(kvs, 'Khung cấu trúc', el('code', 'sk', d.skeleton_fine));
    const pv = el('span');
    if (d.pii_like_patterns.length) d.pii_like_patterns.forEach(n => pv.appendChild(el('span', 'tag', n))); else pv.appendChild(badge('Không thấy', ''));
    kvrow(kvs, 'Dữ liệu nhạy cảm', pv);
    const xh = el('span');
    if ((d.xss_hints || []).length) d.xss_hints.forEach(n => xh.appendChild(el('span', 'tag', n))); else xh.appendChild(badge('Không thấy', ''));
    kvrow(kvs, 'XSS bổ sung', xh);
    ev.appendChild(kvs);
    const na = badge('Chưa có giải thích theo đặc trưng', 'off', 'Các tín hiệu này mô tả cách xử lý request, không quyết định nhãn.');
    na.style.marginTop = '10px'; ev.appendChild(na);
    const ex = card('Thông tin lần chạy'), mt = el('div', 'mt');
    [['Thời gian', ms + ' ms', 'Đo ở trình duyệt, gồm cả mạng'], ['Độ dài nhập', d.input_length + ' ký tự' + (d.truncated ? ' (cắt)' : ''), ''],
     ['Mô hình', ok ? b.data.model : 'không có', ''], ['Trạng thái', ok ? b.data.status.split('.')[0] : 'không có', ok ? b.data.status : '']].forEach(([k, v, tip]) => {
      const m = el('div', 'm'); m.appendChild(el('span', '', k)); m.appendChild(el('b', '', v)); if (tip) m.title = tip; mt.appendChild(m);
    });
    ex.appendChild(mt);
    const ad = badge('Chỉ tư vấn, không chặn', 'on'); ad.style.marginTop = '10px'; ex.appendChild(ad);
    g2.appendChild(ev); g2.appendChild(ex);
    box.appendChild(g2);

    const more = el('details', 'panel more'), dl2 = el('dl');
    more.appendChild(el('summary', '', 'Chi tiết pipeline'));
    [['Sau giải mã', d.decoded], ['Khung mịn', d.skeleton_fine], ['Khung vừa', d.skeleton_mid], ['Khung thô', d.skeleton_coarse],
     ['Nhóm mịn', d.group_fine], ['Nhóm vừa', d.group_mid], ['Nhóm thô', d.group_coarse]].forEach(([k, v]) => kv(dl2, k, v));
    more.appendChild(dl2);
    box.appendChild(more);
  }

  function addHistory(text, b, ms) {
    HIST.unshift({id: seq, text, label: b.res.ok ? b.data.label : '', score: b.res.ok ? b.data.scores[b.data.label] : null, time: new Date().toLocaleTimeString('vi-VN'), ms});
    if (HIST.length > 8) HIST.pop();
    const box = $('hist'); box.textContent = '';
    const p = card('Các lần thử trong phiên này'), list = el('div', 'hist');
    HIST.forEach(h => {
      const it = el('button', 'hi'); it.type = 'button'; it.title = h.time + ', ' + h.ms + ' ms';
      it.appendChild(el('span', '', '#' + h.id));
      it.appendChild(el('span', 'lb ' + h.label, h.label ? (h.label + ' ' + h.score.toFixed(2)) : 'không có dự đoán'));
      it.appendChild(el('span', 'q', h.text.split(NL)[0]));
      it.appendChild(el('span', 'rid', h.time));
      it.onclick = () => { TA.value = h.text; count(); TA.focus(); };
      list.appendChild(it);
    });
    p.appendChild(list);
    p.appendChild(el('p', 'foot', 'Chỉ lưu trong trình duyệt, mất khi tải lại. Bấm một dòng để nạp lại.'));
    box.appendChild(p);
  }

  async function run() {
    const raw = TA.value; err.textContent = ''; $('hint').textContent = '';
    if (!raw.trim()) { setState('err', 'Chưa có nội dung'); err.textContent = 'Dán một request trước khi kiểm tra.'; return; }
    const ex = extract(raw);
    $('hint').textContent = ex.note;
    setState('run', 'Đang phân tích...'); $('go').disabled = true;
    const t0 = performance.now();
    try {
      const [a, b] = await Promise.all([call('/api/inspect', 'POST', {text: ex.text}), call('/api/predict', 'POST', {text: ex.text})]);
      const ms = Math.round(performance.now() - t0);
      if (!a.res.ok) {
        setState('err', 'Lỗi ' + a.res.status);
        if (!err.textContent) err.textContent = 'Server trả về mã ' + a.res.status + '.';
        return;
      }
      seq++;
      showResult(a, b, ms, ex.text, seq);
      addHistory(raw, b, ms);
      setModel(b.res.ok, b.res.ok ? 'Mô hình: đang bật' : 'Mô hình: chưa bật');
      setState('ok', 'Xong sau ' + ms + ' ms');
    } catch (e) {
      setState('err', 'Lỗi kết nối'); err.textContent = 'Không kết nối được server.';
    } finally { $('go').disabled = false; }
  }
  $('go').onclick = run;

  if (!NEEDS_CODE) loadStatus();
  else { $('status-l').textContent = 'Nhập mã truy cập rồi bấm "Tải số liệu".'; $('status-r').textContent = ''; }
</script>
</body>
</html>"""


def make_server(host: str, port: int, root: Path = REPO_ROOT, access_code: str = "") -> ThreadingHTTPServer:
    state = {"failed": deque(), "requests": deque(), "lock": threading.Lock()}

    class Handler(BaseHTTPRequestHandler):
        server_version = "mlweb"
        sys_version = ""

        def log_request(self, code="-", size="-"):
            """Method, path WITHOUT the query string, and status. Never bodies or query values."""
            path = self.path.split("?", 1)[0]
            sys.stderr.write('%s "%s %s" %s\n' % (self.address_string(), self.command, path, code))

        def log_message(self, fmt, *args):  # protocol errors only (log_request is overridden)
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args if args else fmt))

        def _send(self, status: int, payload, content_type: str = "application/json") -> None:
            body = payload.encode("utf-8") if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def _throttled(self) -> bool:
            now = time.monotonic()
            with state["lock"]:
                q = state["requests"]
                while q and now - q[0] > 60:
                    q.popleft()
                if len(q) >= MAX_REQUESTS_PER_MINUTE:
                    return True
                q.append(now)
            return False

        def _gate(self) -> bool:
            """True if the request may continue. Sends the error itself otherwise."""
            if self._throttled():
                self._send(429, {"error": "Too many requests"})
                return False
            if not access_code:
                return True
            now = time.monotonic()
            with state["lock"]:
                f = state["failed"]
                while f and now - f[0] > 60:
                    f.popleft()
                if len(f) >= MAX_FAILED_PER_MINUTE:
                    self._send(429, {"error": "Too many failed attempts"})
                    return False
                ok = hmac.compare_digest(self.headers.get("X-Demo-Code", "").encode("utf-8"), access_code.encode("utf-8"))
                if not ok:
                    f.append(now)
            if not ok:
                self._send(401, {"error": "Access code required"})
            return ok

        def _json_body(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY:
                self._send(413, {"error": "Body too large"})
                return None
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, UnicodeDecodeError):
                self._send(400, {"error": "Invalid JSON"})
                return None
            if not isinstance(data, dict):
                self._send(400, {"error": "JSON object expected"})
                return None
            return data

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/health":
                self._send(200, {"status": "ok", "service": "ml", "model": "none"})
            elif path == "/":
                page = PAGE.replace("{{NEEDS_CODE}}", "true" if access_code else "false")
                self._send(200, page, "text/html")
            elif path == "/api/status":
                if self._gate():
                    self._send(200, load_status(root))
            else:
                self._send(404, {"error": "Not found"})

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            if path not in ("/api/inspect", "/api/predict"):
                self._send(404, {"error": "Not found"})
                return
            if not self._gate():
                return
            data = self._json_body()
            if data is None:
                return
            if path == "/api/predict":
                model = _load_model(root)
                if model is None:
                    self._send(501, {"error": "model_not_available",
                                     "detail": "No model loaded. Advisory only: it never blocks. Start the web with "
                                               "ML_WEB_MODEL=1 and the files in ml_service/model/artifacts to enable it."})
                    return
                ptext = data.get("text")
                if not isinstance(ptext, str):
                    self._send(400, {"error": "'text' must be a string"})
                    return
                ptext = ptext[:MAX_INPUT_CHARS]
                pred = model.predict(ptext)
                _log_webguard_event(data, ptext, pred)
                self._send(200, {"label": pred["label"],
                                 "scores": {k: round(v, 4) for k, v in pred["scores"].items()},
                                 "model": pred["model"], "status": pred["status"],
                                 "advisory": True, "claimable": False})
                return
            text = data.get("text")
            if not isinstance(text, str):
                self._send(400, {"error": "'text' must be a string"})
                return
            self._send(200, inspect_request(text))

    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = ap.parse_args(argv)
    code = os.environ.get("DEMO_ACCESS_CODE", "").strip()
    if os.environ.get("REQUIRE_ACCESS_CODE", "").strip().lower() in ("1", "true", "yes"):
        if len(code) < MIN_CODE_LEN:   # public deployment must never start without a real code
            print(f"Refusing to start: REQUIRE_ACCESS_CODE is set but DEMO_ACCESS_CODE is missing or "
                  f"shorter than {MIN_CODE_LEN} characters.", file=sys.stderr)
            return 2
    server = make_server(args.host, args.port, REPO_ROOT, code)
    print(f"ml web on http://{args.host}:{args.port} (access code {'required' if code else 'not set'})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
