"""M1 step 1: read licensed raw sources into one normalized JSONL (stdlib only).

Never copies cookies, bodies, IPs or user agents. Unknown label values abort the run;
nothing is silently dropped. Excluded rows are counted by reason.

Usage (from the repo root):
  python ml_service/pipeline/step1_ingest.py --config ml_service/pipeline/config_m1.json
Exit codes: 0 ok, 2 integrity/schema problem, 3 unknown label values.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


class IntegrityError(Exception):
    pass


class UnknownLabelError(Exception):
    pass


def _flag(value) -> int:
    v = (value or "").strip().lower()
    if v in ("1", "1.0", "true"):
        return 1
    if v in ("0", "0.0", "false", ""):
        return 0
    raise ValueError(value)


def _status(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _record(name, sc, source_row, label, label_raw, method, raw_input, status, max_chars):
    text, truncated = common.decode_input(raw_input or "", max_chars)
    skel = common.short_hash(common.skeleton(text))
    skel2 = common.short_hash(common.coarse_skeleton(text))
    skel_mid = common.short_hash(common.mid_skeleton(text))
    return {
        "record_id": f"{name}:{source_row}",
        "source": name,
        "source_row": source_row,
        "label": label,
        "label_raw": label_raw,
        "label_source": sc["label_source"],
        "method": method,
        "request_input": text,
        "input_kind": sc["input_kind"],
        "input_truncated": truncated,
        "status": status,
        "skel": skel,
        "skel2": skel2,
        "skel_mid": skel_mid,
        "dup_key": common.short_hash(f"{method}|{text}|{status}"),
        "license_status": sc["license_status"],
    }


def read_sr_bh(name, sc, path, cfg, out):
    max_chars = cfg["ingest"]["max_input_chars"]
    need = {sc["request_column"], sc["method_column"], sc["status_column"],
            sc["normal_column"], sc["sqli_column"], *sc["attack_columns"]}
    stats = {"rows_read": 0, "kept": 0, "excluded": Counter(), "labels": Counter(),
             "detail": Counter()}
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        reader = csv.DictReader(fh)
        missing = need - set(reader.fieldnames or [])
        if missing:
            raise IntegrityError(f"{name}: missing columns {sorted(missing)}")
        for i, row in enumerate(reader, start=1):
            stats["rows_read"] += 1
            try:
                normal = _flag(row[sc["normal_column"]])
                attacks = [c for c in sc["attack_columns"] if _flag(row[c]) == 1]
            except (ValueError, KeyError, TypeError):
                stats["excluded"]["malformed_row"] += 1
                continue
            raw = ";".join((["000-normal"] if normal else []) + attacks)
            if normal and not attacks:
                label = "normal"
            elif not normal and attacks == [sc["sqli_column"]]:
                label = "sqli"
            elif normal and attacks:
                stats["excluded"]["normal_and_attack_conflict"] += 1
                continue
            elif not normal and not attacks:
                stats["excluded"]["no_label"] += 1
                continue
            elif sc["sqli_column"] in attacks:
                stats["excluded"]["multi_label_with_sqli"] += 1
                continue
            else:
                stats["excluded"]["other_attack_class"] += 1
                codes = [a.split(" - ")[0] for a in attacks]
                stats["detail"][";".join(codes) if len(codes) <= 4 else "5+labels"] += 1
                continue
            rec = _record(name, sc, i, label, raw, (row[sc["method_column"]] or "").upper(),
                          row[sc["request_column"]], _status(row[sc["status_column"]]), max_chars)
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            stats["kept"] += 1
            stats["labels"][label] += 1
    return stats


def read_httpparams(name, sc, path, cfg, out):
    max_chars = cfg["ingest"]["max_input_chars"]
    need = {sc["payload_column"], sc["attack_type_column"], sc["label_column"]}
    stats = {"rows_read": 0, "kept": 0, "excluded": Counter(), "labels": Counter(),
             "unknown_values": Counter()}
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        reader = csv.DictReader(fh)
        missing = need - set(reader.fieldnames or [])
        if missing:
            raise IntegrityError(f"{name}: missing columns {sorted(missing)}")
        for i, row in enumerate(reader, start=1):
            stats["rows_read"] += 1
            at = (row[sc["attack_type_column"]] or "").strip().lower()
            lab = (row[sc["label_column"]] or "").strip().lower()
            if at in sc["label_map"]:
                label = sc["label_map"][at]
            elif at in sc["exclude_types"]:
                stats["excluded"]["out_of_scope_class"] += 1
                continue
            else:
                stats["unknown_values"][at] += 1
                stats["excluded"]["unknown_label_value"] += 1
                continue
            if (at == "norm") != (lab == "norm"):
                stats["excluded"]["label_inconsistent"] += 1
                continue
            rec = _record(name, sc, i, label, at, None, row[sc["payload_column"]], None, max_chars)
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            stats["kept"] += 1
            stats["labels"][label] += 1
    return stats


READERS = {"sr_bh_capec_csv": read_sr_bh, "httpparams_csv": read_httpparams}


def run(cfg, root: Path) -> int:
    common.set_csv_limit()
    interim = root / cfg["paths"]["interim"]
    results = root / cfg["paths"]["results"]
    interim.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    out_path = interim / "records.jsonl"
    summary = {"config_version": cfg["config_version"], "config_sha256": common.config_hash(cfg),
               "sources": {}, "skipped": {}}
    unknown_total = Counter()
    with open(out_path, "w", encoding="utf-8", newline="\n") as out:
        for name, sc in cfg["sources"].items():
            if sc["role"] != "train_pool":
                summary["skipped"][name] = sc["role"]
                continue
            path = root / cfg["paths"]["raw_root"] / sc["path"]
            if not path.exists():
                raise IntegrityError(f"{name}: file not found: {path}")
            sha = common.sha256_file(path)
            expected = (sc.get("expected_sha256") or "").lower()
            if expected and sha.lower() != expected:
                raise IntegrityError(f"{name}: SHA-256 mismatch (got {sha}, expected {expected})")
            stats = READERS[sc["format"]](name, sc, path, cfg, out)
            accepted = [sc.get("expected_rows"), *sc.get("expected_rows_alt", [])]
            entry = {"file": sc["path"], "sha256": sha, "license_status": sc["license_status"],
                     "rows_read": stats["rows_read"], "expected_rows": sc.get("expected_rows"),
                     "rows_match_expected": stats["rows_read"] in accepted,
                     "rows_note": sc.get("expected_rows_note", ""),
                     "excluded_detail": dict(stats.get("detail", Counter()).most_common(25)),
                     "kept": stats["kept"], "excluded": dict(stats["excluded"]),
                     "labels_kept": dict(stats["labels"])}
            summary["sources"][name] = entry
            unknown_total.update(stats.get("unknown_values", {}))
    summary["records_sha256"] = common.sha256_file(out_path)
    summary["unknown_label_values"] = dict(unknown_total)
    (results / "m1_ingest_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    for name, e in summary["sources"].items():
        flag = "" if e["rows_match_expected"] else "  <-- row count differs from expected"
        print(f"{name}: read={e['rows_read']} kept={e['kept']} excluded={e['excluded']}{flag}")
    if unknown_total:
        print(f"UNKNOWN label values (not ingested silently): {dict(unknown_total)}", file=sys.stderr)
        return 3
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--root", default=".")
    args = ap.parse_args(argv)
    try:
        return run(common.load_config(args.config), Path(args.root).resolve())
    except IntegrityError as exc:
        print(f"INTEGRITY ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
