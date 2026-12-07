"""Pre-push check: stop datasets, big files and key-like strings from reaching a public repo.

Run from the repo root BEFORE `git add` / `git push`:  python ml_service/pipeline/repo_check.py
It lists the files git would publish (tracked + untracked-not-ignored). Matches are reported by
file and line only; values are never printed.
Exit codes: 0 no FAIL, 1 at least one FAIL, 2 not a git repository or git missing.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
DATA_NAMES = re.compile(
    r"(data_capec_multilabel|payload_(full|train|test)|learning_dataset\.xml|normalTraffic|"
    r"anomalousTraffic|xml_(train|test)\.txt|records\.jsonl|(^|/)split\.csv$)", re.I)
DATA_DIRS = (".data/", "ml_service/data/raw/", "ml_service/data/interim/")
KEY_PATTERNS = (
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9_\-]{20,}['\"]"),
)
TEXT_EXT = {".py", ".md", ".txt", ".json", ".yaml", ".yml", ".xml", ".ps1", ".sh", ".conf",
            ".csv", ".jsonl", ".env", ".example", ".cfg", ".ini", ".toml", ".lock"}


def git_files(root: Path):
    def ls(*args):
        out = subprocess.run(["git", *args, "-z"], cwd=root, capture_output=True, check=True)
        return [p for p in out.stdout.decode("utf-8", "replace").split("\0") if p]
    return sorted(set(ls("ls-files") + ls("ls-files", "--others", "--exclude-standard")))


def check(root: Path):
    findings = []  # (level, path, message)
    for rel in git_files(root):
        path = root / rel
        if not path.is_file():
            continue
        norm = rel.replace("\\", "/")
        size = path.stat().st_size
        if size > MAX_BYTES:
            findings.append(("FAIL", norm, f"file is {size / 1e6:.1f} MB (limit {MAX_BYTES // 2**20} MB)"))
        if norm.startswith(DATA_DIRS) or DATA_NAMES.search(norm):
            findings.append(("FAIL", norm, "looks like dataset or derived data: do not publish"))
        if norm == ".env" or norm.endswith("/.env"):
            findings.append(("FAIL", norm, ".env must never be published"))
        if norm.startswith(".md/"):
            findings.append(("WARN", norm, "handoff docs (team names, plans) would be published"))
        if path.suffix.lower() in TEXT_EXT and size <= 2 * 1024 * 1024:
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for n, line in enumerate(lines, start=1):
                if any(p.search(line) for p in KEY_PATTERNS):
                    findings.append(("WARN", f"{norm}:{n}", "key-like string (value not shown): verify it is fake"))
    return findings


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    root = Path(".").resolve()
    try:
        findings = check(root)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("Not a git repository (or git is not installed). Clone the repo first.", file=sys.stderr)
        return 2
    for level, where, msg in findings:
        print(f"[{level}] {where}: {msg}")
    fails = sum(1 for f in findings if f[0] == "FAIL")
    warns = sum(1 for f in findings if f[0] == "WARN")
    print(f"repo_check: {fails} FAIL, {warns} WARN")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
