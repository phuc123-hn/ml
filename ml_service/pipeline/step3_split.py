"""M1 step 3: group-aware, deterministic train/val/test split.

Group = label + skeleton hash. Assignment is by hash of (salt, group): no RNG, so no seed;
the salt and the config hash go into the manifest. Skeletons seen under more than one label
are excluded (label conflict). Each group keeps at most max_rows_per_group rows.
Outputs: data/processed/split.csv, split_manifest.json, reports/results/m1_split_check.csv.
Exit code: 0 if no FAIL, 1 otherwise (PENDING labels do not fail).
"""
from __future__ import annotations

import argparse
import csv
import heapq
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

SPLITS = ("train", "val", "test")


def assign_groups(group_ids, ratios, salt):
    """Return {group_id: split} for the groups of ONE label."""
    ordered = sorted(group_ids, key=lambda g: common.sha256_text(f"{salt}|{g}"))
    n = len(ordered)
    if n < 3:
        return {g: "train" for g in ordered}, False
    n_val = max(1, round(ratios["val"] * n))
    n_test = max(1, round(ratios["test"] * n))
    n_train = n - n_val - n_test
    if n_train < 1:
        return {g: "train" for g in ordered}, False
    out = {}
    for i, g in enumerate(ordered):
        out[g] = "train" if i < n_train else ("val" if i < n_train + n_val else "test")
    return out, True


def run(cfg, root: Path) -> int:
    sp = cfg["split"]
    level = sp.get("group_level", "coarse")
    kf = common.GROUP_FIELDS[level]
    records_path = root / cfg["paths"]["interim"] / "records.jsonl"
    processed = root / cfg["paths"]["processed"]
    results = root / cfg["paths"]["results"]
    processed.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    if not records_path.exists():
        print("Run step1_ingest.py first.", file=sys.stderr)
        return 2

    skel_labels = defaultdict(set)
    group_rows = Counter()
    for line in open(records_path, encoding="utf-8"):
        r = json.loads(line)
        skel_labels[r[kf]].add(r["label"])
        group_rows[(r["label"], r[kf])] += 1
    conflict = {s for s, ls in skel_labels.items() if len(ls) > 1}

    by_label = defaultdict(list)
    for (lab, skel) in group_rows:
        if skel not in conflict:
            by_label[lab].append(f"{lab}:{skel}")
    group_split, split_ok = {}, {}
    for lab, gids in by_label.items():
        mapping, ok = assign_groups(gids, sp["ratios"], sp["salt"])
        group_split.update(mapping)
        split_ok[lab] = ok

    cap = sp["max_rows_per_group"]
    heaps = defaultdict(list)  # group_id -> max-heap of (-hash, record_id, source)
    excluded_conflict = 0
    for line in open(records_path, encoding="utf-8"):
        r = json.loads(line)
        if r[kf] in conflict:
            excluded_conflict += 1
            continue
        gid = f"{r['label']}:{r[kf]}"
        h = int(common.sha256_text(f"{sp['salt']}|{r['record_id']}")[:15], 16)
        heapq.heappush(heaps[gid], (-h, r["record_id"], r["source"], r["label"]))
        if len(heaps[gid]) > cap:
            heapq.heappop(heaps[gid])

    split_path = processed / "split.csv"
    rows_by = Counter()
    groups_by = defaultdict(set)
    sources_by = defaultdict(set)
    kept_total = 0
    with open(split_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["record_id", "split", "label", "source", "group_id"])
        for gid in sorted(heaps):
            split = group_split[gid]
            for _, rid, src, lab in sorted(heaps[gid], key=lambda t: t[1]):
                w.writerow([rid, split, lab, src, gid])
                rows_by[(lab, split)] += 1
                groups_by[(lab, split)].add(gid)
                sources_by[(lab, split)].add(src)
                kept_total += 1
    total_rows = sum(group_rows.values())

    # verification from the written file: no group crosses splits
    seen = defaultdict(set)
    with open(split_path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            seen[row["group_id"]].add(row["split"])
    crossing = [g for g, s in seen.items() if len(s) > 1]

    checks = [("no group appears in more than one split", "FAIL" if crossing else "PASS",
               f"{len(crossing)} crossing groups")]
    labels = cfg["labels"]
    for lab in labels["all"]:
        if lab not in by_label:
            checks.append((f"label '{lab}' present", "PENDING" if lab in labels["pending_lab_data"] else "FAIL",
                           "no data"))
            continue
        if not split_ok[lab]:
            checks.append((f"label '{lab}' splittable", "FAIL",
                           f"{len(by_label[lab])} groups: too few for train/val/test"))
            continue
        missing = [s for s in SPLITS if rows_by[(lab, s)] == 0]
        checks.append((f"label '{lab}' present in every split", "FAIL" if missing else "PASS",
                       f"missing: {missing}" if missing else
                       ", ".join(f"{s}={len(groups_by[(lab, s)])} groups" for s in SPLITS)))
        thin = [s for s in ("val", "test") if len(groups_by[(lab, s)]) < 3]
        if thin:
            checks.append((f"label '{lab}' has >= 3 groups in val and test", "WARN",
                           f"too few in {thin}: intervals will be very wide"))

    with open(results / "m1_split_check.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["label", "split", "rows", "groups", "sources"])
        for lab in labels["all"]:
            for s in SPLITS:
                w.writerow([lab, s, rows_by[(lab, s)], len(groups_by[(lab, s)]),
                            "+".join(sorted(sources_by[(lab, s)]))])

    manifest = {
        "config_version": cfg["config_version"], "config_sha256": common.config_hash(cfg),
        "split_method": f"hash-ordered {level} groups per label, quota by ratio; deterministic, no RNG, no seed",
        "group_level": level,
        "salt": sp["salt"], "ratios": sp["ratios"], "max_rows_per_group": cap,
        "records_sha256": common.sha256_file(records_path), "split_sha256": common.sha256_file(split_path),
        "rows_in_records": total_rows, "rows_in_split": kept_total,
        "rows_excluded_label_conflict": excluded_conflict,
        "rows_dropped_by_group_cap": total_rows - excluded_conflict - kept_total,
        "conflict_skeletons": len(conflict),
        "checks": [{"check": c, "status": s, "detail": d} for c, s, d in checks],
    }
    (processed / "split_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"records={total_rows} kept={kept_total} conflict_rows={excluded_conflict} "
          f"cap_dropped={manifest['rows_dropped_by_group_cap']}")
    for lab in labels["all"]:
        if lab in by_label:
            print(f"  {lab}: " + ", ".join(
                f"{sp_}={rows_by[(lab, sp_)]} rows/{len(groups_by[(lab, sp_)])} groups" for sp_ in SPLITS))
    for c, s, d in checks:
        print(f"[{s}] {c}: {d}")
    return 1 if any(s == "FAIL" for _, s, _ in checks) else 0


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
