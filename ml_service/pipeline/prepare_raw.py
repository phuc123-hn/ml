"""Copy the downloaded datasets into the clean layout that step1_ingest.py expects.

Run from the repo root:  python ml_service/pipeline/prepare_raw.py
It COPIES (never moves or edits) the two needed CSV files from the folders you downloaded
(names starting with 'SR-BH' and 'HttpParams' inside .data/) to .data/clean/<source>/.
.data/ is git-ignored, so the data cannot be committed by accident.
Exit codes: 0 ok, 2 a folder or file was not found (or found more than once).
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

TARGETS = (
    ("sr_bh_2020", "sr-bh", "data_capec_multilabel.csv"),
    ("httpparams", "httpparams", "payload_full.csv"),
)


def run(data_dir: Path, out_dir: Path) -> int:
    if not data_dir.is_dir():
        print(f"Folder not found: {data_dir}", file=sys.stderr)
        return 2
    code = 0
    for dest, prefix, filename in TARGETS:
        folders = [d for d in data_dir.iterdir() if d.is_dir() and d.name.lower().startswith(prefix)]
        found = [p for d in folders for p in d.rglob(filename)]
        if len(found) != 1:
            print(f"[{dest}] expected exactly one '{filename}' under a folder starting with "
                  f"'{prefix}', found {len(found)}", file=sys.stderr)
            code = 2
            continue
        target = out_dir / dest / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.stat().st_size == found[0].stat().st_size:
            print(f"[{dest}] already present: {target}")
            continue
        shutil.copy2(found[0], target)
        print(f"[{dest}] copied -> {target} ({target.stat().st_size / 1e6:.1f} MB)")
    return code


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # folder names may contain characters the console lacks
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=".data")
    ap.add_argument("--out-dir", default=".data/clean")
    args = ap.parse_args(argv)
    return run(Path(args.data_dir), Path(args.out_dir))


if __name__ == "__main__":
    sys.exit(main())
