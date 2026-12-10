"""Load rows for the model. Only train and val can be loaded; the test split stays locked until M5."""
from __future__ import annotations

import csv
import hashlib
import json

import numpy as np


class TestLocked(RuntimeError):
    pass


class GroupLeak(RuntimeError):
    pass


def rank_hash(salt: str, key: str) -> int:
    return int(hashlib.sha256(f"{salt}|{key}".encode("utf-8")).hexdigest()[:15], 16)


def sha256_file(path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def load_splits(split_csv, records_jsonl, spec, salt="model-dev"):
    """spec = {"train": cap_per_label_source or None, "val": None} -> {split: dict of numpy arrays}.

    Arrays: id, label, source, group, text, rank (deterministic subsample order). One pass over records.jsonl.
    """
    locked = set(spec) - {"train", "val"}
    if locked:
        raise TestLocked("only train/val can be loaded before M5 (the test split is touched once)")
    by_split = {s: [] for s in spec}
    group_splits = {}
    with open(split_csv, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            group_splits.setdefault(r["group_id"], set()).add(r["split"])   # metadata only, no content
            if r["split"] in by_split:
                r["rank"] = rank_hash(salt, r["record_id"])
                by_split[r["split"]].append(r)
    crossing = [g for g, s in group_splits.items() if len(s) > 1]
    if crossing:
        raise GroupLeak(f"{len(crossing)} groups appear in more than one split")
    for s, cap in spec.items():
        if cap:
            buckets = {}
            for r in by_split[s]:
                buckets.setdefault((r["label"], r["source"]), []).append(r)
            by_split[s] = [r for k in sorted(buckets) for r in sorted(buckets[k], key=lambda x: x["rank"])[:cap]]
    need = {r["record_id"] for rows in by_split.values() for r in rows}
    text = {}
    with open(records_jsonl, encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            if rec["record_id"] in need:
                text[rec["record_id"]] = rec["request_input"]
    missing = need - text.keys()
    if missing:
        raise ValueError(f"{len(missing)} record_ids of split.csv not found in records.jsonl (stale files?)")
    out = {}
    for s, rows in by_split.items():
        out[s] = {
            "id": np.array([r["record_id"] for r in rows], dtype=object),
            "label": np.array([r["label"] for r in rows], dtype=object),
            "source": np.array([r["source"] for r in rows], dtype=object),
            "group": np.array([r["group_id"] for r in rows], dtype=object),
            "text": np.array([text[r["record_id"]] for r in rows], dtype=object),
            "rank": np.array([r["rank"] for r in rows], dtype=np.int64),
        }
    return out
