"""M1 step 2: audit the normalized records before any model is trained.

Writes ml_service/reports/data_audit.md and CSVs under ml_service/reports/results/.
Counts and checks only: no request content is printed or written to the report.
Exit code: 0 if no FAIL, 1 if at least one FAIL (WARN and PENDING do not fail).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def _pct(sorted_vals, q):
    if not sorted_vals:
        return 0
    return sorted_vals[min(len(sorted_vals) - 1, int(q * (len(sorted_vals) - 1)))]


def collect(records_path: Path, key_field: str):
    label_source = Counter()
    groups_fine = defaultdict(set)      # (label, source) -> fine skeleton hashes
    groups_coarse = defaultdict(set)    # (label, source) -> coarse skeleton hashes
    groups_mid = defaultdict(set)       # (label, source) -> mid skeleton hashes
    key_labels = defaultdict(set)       # split-level key -> labels
    key_sources = defaultdict(set)      # split-level key -> sources
    group_rows = Counter()              # (label, key) -> rows
    dup_sources = {}
    dup_count = Counter()
    seen = defaultdict(set)
    lengths = defaultdict(list)
    slash_start = defaultdict(lambda: [0, 0])
    secret_hits = defaultdict(Counter)
    fields_seen = set()
    for line in open(records_path, encoding="utf-8"):
        r = json.loads(line)
        fields_seen.update(r.keys())
        lab, src = r["label"], r["source"]
        label_source[(lab, src)] += 1
        groups_fine[(lab, src)].add(r["skel"])
        groups_coarse[(lab, src)].add(r["skel2"])
        groups_mid[(lab, src)].add(r["skel_mid"])
        key = r[key_field]
        key_labels[key].add(lab)
        key_sources[key].add(src)
        group_rows[(lab, key)] += 1
        dup_sources.setdefault(r["dup_key"], set()).add(src)
        if r["dup_key"] in seen[src]:
            dup_count[src] += 1
        seen[src].add(r["dup_key"])
        text = r["request_input"]
        lengths[lab].append(len(text))
        slash_start[src][0] += 1 if text.startswith("/") else 0
        slash_start[src][1] += 1
        for pname, pat in common.SECRET_PATTERNS.items():
            if pat.search(text):
                secret_hits[src][pname] += 1
    return {
        "label_source": label_source, "groups_fine": groups_fine, "groups_coarse": groups_coarse, "groups_mid": groups_mid,
        "key_labels": key_labels, "key_sources": key_sources, "group_rows": group_rows,
        "dup_sources": dup_sources, "dup_count": dup_count, "lengths": lengths,
        "slash_start": slash_start, "secret_hits": secret_hits, "fields_seen": fields_seen,
    }


def _union(groups, lab):
    return set().union(*[g for (l, _), g in groups.items() if l == lab]) if groups else set()


def run(cfg, root: Path) -> int:
    reports = root / cfg["paths"]["reports"]
    results = root / cfg["paths"]["results"]
    reports.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    records_path = root / cfg["paths"]["interim"] / "records.jsonl"
    summary_path = results / "m1_ingest_summary.json"
    if not records_path.exists() or not summary_path.exists():
        print("Run step1_ingest.py first.", file=sys.stderr)
        return 2
    ingest = json.loads(summary_path.read_text(encoding="utf-8"))
    level = cfg["split"].get("group_level", "coarse")
    key_field = common.GROUP_FIELDS[level]
    d = collect(records_path, key_field)
    labels = cfg["labels"]
    checks = []  # (id, status, detail)

    checks.append(("C1 raw checksums match config", "PASS",
                   "; ".join(f"{n}: {e['sha256'][:12]}..." for n, e in ingest["sources"].items())))
    bad = [f"{n}: read {e['rows_read']} vs expected {e['expected_rows']}"
           for n, e in ingest["sources"].items() if not e["rows_match_expected"]]
    notes = [f"{n}: {e['rows_note']}" for n, e in ingest["sources"].items() if e.get("rows_note")]
    checks.append(("C2 row counts match the source description", "WARN" if bad else "PASS",
                   "; ".join(bad) or ("accepted with note: " + "; ".join(notes) if notes else "all match")))
    leaked = sorted(set(common.FORBIDDEN_FIELDS) & d["fields_seen"])
    checks.append(("C3 no cookie/body/IP/user-agent fields in interim data",
                   "FAIL" if leaked else "PASS", ", ".join(leaked) or "none present"))
    total_hits = sum(sum(c.values()) for c in d["secret_hits"].values())
    detail = "; ".join(f"{s}: {dict(c)}" for s, c in sorted(d["secret_hits"].items())) or "no matches"
    checks.append(("C4 secret/PII-like patterns in request_input (counts only; mask in M2)",
                   "WARN" if total_hits else "PASS", detail))
    kept_labels = {lab for (lab, _) in d["label_source"]}
    for lab in labels["all"]:
        if lab in kept_labels:
            continue
        status = "PENDING" if lab in labels["pending_lab_data"] else "FAIL"
        checks.append((f"C5 label '{lab}' has data", status,
                       "no source in the pool yet (needs lab data)" if status == "PENDING" else "no rows after mapping"))

    label_rows = Counter()
    for (lab, _), n in d["label_source"].items():
        label_rows[lab] += n
    gf = {lab: len(_union(d["groups_fine"], lab)) for lab in kept_labels}
    gm = {lab: len(_union(d["groups_mid"], lab)) for lab in kept_labels}
    gc = {lab: len(_union(d["groups_coarse"], lab)) for lab in kept_labels}
    per_label_groups = {"fine": gf, "mid": gm, "coarse": gc}[level]
    floor, want = cfg["audit"]["min_groups_hard_floor"], cfg["audit"]["min_groups_per_label"]
    for lab in sorted(per_label_groups):
        n = per_label_groups[lab]
        tag = f"{n} {level} groups (fine {gf[lab]}, mid {gm[lab]}, coarse {gc[lab]}) for {label_rows[lab]} rows"
        if n < floor:
            checks.append((f"C6 groups for '{lab}'", "FAIL", f"{tag}: cannot split"))
        elif n < want:
            checks.append((f"C6 groups for '{lab}'", "WARN", f"{tag} (target >= {want})"))
        else:
            checks.append((f"C6 groups for '{lab}'", "PASS", tag))
    for lab in sorted(kept_labels):
        ratio = gf[lab] / label_rows[lab] if label_rows[lab] else 0
        if ratio > 0.5:
            checks.append((f"C6b '{lab}': fine groups per row", "WARN",
                           f"{ratio:.2f}: fine groups are nearly one per row, so they do not prove independence"))
    for lab in sorted(kept_labels):
        srcs = sorted({s for (l, s) in d["label_source"] if l == lab})
        checks.append((f"C7 sources for '{lab}'", "PASS" if len(srcs) >= 2 else "WARN",
                       ", ".join(srcs) + ("" if len(srcs) >= 2 else " (single source: model may learn the source)")))
    overlap = sum(1 for s in d["dup_sources"].values() if len(s) > 1)
    checks.append(("C8 exact duplicates across sources (distinct keys)", "WARN" if overlap else "PASS", str(overlap)))
    conflicts = [k for k, ls in d["key_labels"].items() if len(ls) > 1]
    checks.append((f"C9 {level} groups seen under more than one label", "WARN" if conflicts else "PASS",
                   f"{len(conflicts)} (step3 excludes these groups)"))
    fr = {s: (a / b if b else 0.0) for s, (a, b) in d["slash_start"].items()}
    spread = (max(fr.values()) - min(fr.values())) if fr else 0.0
    checks.append(("C10 input format differs by source (starts with '/')",
                   "WARN" if spread > 0.5 else "PASS", ", ".join(f"{s}: {v:.1%}" for s, v in sorted(fr.items()))))

    pairs = Counter()
    pair_rows = Counter()
    for k in conflicts:
        tag = ("+".join(sorted(d["key_labels"][k])), "+".join(sorted(d["key_sources"][k])))
        pairs[tag] += 1
        pair_rows[tag] += sum(d["group_rows"][(lab, k)] for lab in d["key_labels"][k])
    share = {}
    for (lab, _), n in d["group_rows"].items():
        share[lab] = max(share.get(lab, 0), n)

    with open(results / "m1_label_source.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["label", "source", "rows", "fine_groups", "mid_groups", "coarse_groups"])
        for (lab, src), n in sorted(d["label_source"].items()):
            w.writerow([lab, src, n, len(d["groups_fine"][(lab, src)]), len(d["groups_mid"][(lab, src)]),
                        len(d["groups_coarse"][(lab, src)])])
    with open(results / "m1_length_stats.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["label", "n", "min", "p50", "p95", "max"])
        for lab, vals in sorted(d["lengths"].items()):
            v = sorted(vals)
            w.writerow([lab, len(v), v[0], _pct(v, 0.5), _pct(v, 0.95), v[-1]])
    with open(results / "m1_conflicts.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["level", "labels", "sources", "groups", "rows"])
        for tag, n in pairs.most_common():
            w.writerow([level, tag[0], tag[1], n, pair_rows[tag]])

    fails = [c for c in checks if c[1] == "FAIL"]
    lines = ["# Data audit (M1)", "",
             f"Config `{ingest['config_version']}` (sha256 `{ingest['config_sha256'][:12]}...`); "
             f"records file sha256 `{ingest['records_sha256'][:12]}...`. Group level used for the split: **{level}**.", "",
             "Generated by `step2_audit.py`. Counts only; no request content is shown.", "",
             "## Rows kept and excluded per source", "",
             "| Source | Rows read | Kept | Excluded (reason: n) |", "|---|---|---|---|"]
    for n, e in ingest["sources"].items():
        lines.append(f"| {n} | {e['rows_read']} | {e['kept']} | {e['excluded']} |")
    for n, e in ingest["sources"].items():
        if e.get("excluded_detail"):
            lines += ["", f"Excluded `other_attack_class` rows in {n} by CAPEC label code(s): {e['excluded_detail']}"]
    lines += ["", "## Label x source (rows / groups at each level)", "",
              "| Label | Source | Rows | Fine | Mid | Coarse |", "|---|---|---|---|---|---|"]
    for (lab, src), n in sorted(d["label_source"].items()):
        lines.append(f"| {lab} | {src} | {n} | {len(d['groups_fine'][(lab, src)])} | "
                     f"{len(d['groups_mid'][(lab, src)])} | {len(d['groups_coarse'][(lab, src)])} |")
    lines += ["", f"## Label totals (largest group is at the {level} level)", "",
              "| Label | Rows | Fine | Mid | Coarse | Largest group (rows, share) |", "|---|---|---|---|---|---|"]
    for lab in sorted(kept_labels):
        big = share.get(lab, 0)
        lines.append(f"| {lab} | {label_rows[lab]} | {gf[lab]} | {gm[lab]} | {gc[lab]} | {big} ({big / label_rows[lab]:.1%}) |")
    lines += ["", "Exact duplicate rows inside a source: " +
              (", ".join(f"{s}: {n}" for s, n in sorted(d["dup_count"].items())) or "none")]
    if pairs:
        lines += ["", f"## Groups seen under more than one label ({level} level)", "",
                  "| Labels | Sources | Groups | Rows |", "|---|---|---|---|"]
        for tag, n in pairs.most_common(15):
            lines.append(f"| {tag[0]} | {tag[1]} | {n} | {pair_rows[tag]} |")
    lines += ["", "## Checks", "", "| Check | Status | Detail |", "|---|---|---|"]
    for cid, st, det in checks:
        lines.append(f"| {cid} | **{st}** | {det} |")
    lines += ["", "## Limitations (read with the numbers)", "",
              "- Groups come from heuristic skeletons (numbers, hex, literals and, at the coarse level, identifiers "
              "masked). They reduce but do not remove near-duplicates across splits.",
              "- Labels are the sources' own: SR-BH from ModSecurity CRS (reviewed by the authors), "
              "HttpParams from attack tools. Neither is a hand-checked gold label.",
              "- SR-BH labels may depend on request parts that were dropped (cookie, body, headers); identical "
              "request lines under different labels are excluded as conflicts.",
              "- Rows with other attack classes or multiple labels were excluded, so a model trained on "
              "this pool has never seen them and will force them into one of the four classes.",
              "- `brute_force` has no source yet; it needs lab data with a time window.",
              "- `xss` comes from one source and one tool family; its test numbers will be optimistic.",
              "- Public data is not real traffic of the target site.", ""]
    (reports / "data_audit.md").write_text("\n".join(lines), encoding="utf-8")
    for cid, st, det in checks:
        print(f"[{st}] {cid}: {det}")
    return 1 if fails else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--root", default=".")
    ap.add_argument("--group-level", choices=sorted(common.GROUP_FIELDS), help="override split.group_level")
    args = ap.parse_args(argv)
    cfg = common.load_config(args.config)
    if args.group_level:
        cfg["split"]["group_level"] = args.group_level
    return run(cfg, Path(args.root).resolve())


if __name__ == "__main__":
    sys.exit(main())
