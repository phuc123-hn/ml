"""webguard_event.py - write one JSON line per flagged request, for Wazuh to read. Standard library only.

Privacy by default: the raw request is NOT written. Only path, parameter NAMES, a SHA-256 of the
payload and its length. Add nothing else without a reason.
The ML fields are ADVISORY: they never raise an alert above level 6 (see webguard_rules.xml).

Use in the web app (3 lines):
    from webguard_event import log_event
    pred = b3.predict(request_text)                      # optional; None if no model
    log_event(src_ip=ip, method="GET", path=path, query=query, guard_decision=decision,
              guard_reason=reason_code, ml_pred=pred)

Log file: env WEBGUARD_LOG, default /var/log/webguard/events.jsonl (Linux) or ./logs/webguard_events.jsonl.
"""
import hashlib, json, os, threading, time
from urllib.parse import parse_qsl

ML_ADVISORY_CUTOFF = 0.90   # for the "ml flagged" field only; NOT a decision threshold, NOT claimable
_LOCK = threading.Lock()


def _default_path():
    p = os.environ.get("WEBGUARD_LOG")
    if p:
        return p
    if os.name == "posix" and os.path.isdir("/var/log/webguard"):
        return "/var/log/webguard/events.jsonl"
    return os.path.join("logs", "webguard_events.jsonl")


def build_event(src_ip, method, path, query="", guard_decision="allow", guard_reason="",
                ml_pred=None, extra=None):
    payload = (path or "") + ("?" + query if query else "")
    names = sorted({k for k, _ in parse_qsl(query or "", keep_blank_values=True)})[:20]
    ev = {
        "integration": "webguard",
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z") or time.strftime("%Y-%m-%dT%H:%M:%S"),
        "srcip": src_ip or "",
        "wg_method": method,
        "wg_path": (path or "")[:200],
        "wg_params": ",".join(names),
        "wg_payload_sha256": hashlib.sha256(payload.encode("utf-8", "replace")).hexdigest(),
        "wg_payload_len": len(payload),
        "wg_decision": guard_decision,          # allow | warn | block  (from Guard rules)
        "wg_reason": guard_reason,
        "wg_ml_label": "",
        "wg_ml_score": 0.0,
        "wg_ml_flag": "no",
        "wg_ml_model": "",
    }
    if ml_pred:
        label = ml_pred["label"]
        score = round(float(ml_pred["scores"][label]), 4)
        ev.update(wg_ml_label=label, wg_ml_score=score, wg_ml_model=ml_pred.get("model", ""),
                  wg_ml_flag="yes" if (label != "normal" and score >= ML_ADVISORY_CUTOFF) else "no")
    if extra:
        ev.update(extra)
    return ev


def is_flagged(ev):
    return ev["wg_decision"] != "allow" or ev["wg_ml_flag"] == "yes"


def log_event(*args, always=False, log_path=None, **kw):
    """Write the event if it is flagged (or always=True). Never raises: logging must not break the web."""
    try:
        ev = build_event(*args, **kw)
        if not (always or is_flagged(ev)):
            return None
        p = log_path or _default_path()
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        line = json.dumps(ev, ensure_ascii=False, separators=(",", ":"))
        with _LOCK, open(p, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        return ev
    except Exception:
        return None
