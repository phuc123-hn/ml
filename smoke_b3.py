"""smoke_b3.py - send fake requests through the saved B3 model and print what it says.
Exploration only: NOT a measurement, NOT for slides. Standard library only.
Usage (from the repo root):
  python smoke_b3.py                                   # uses smoke_requests.txt next to this file
  python smoke_b3.py --file my_tries.txt --model ml_service/model/artifacts/b3_dev.json
"""
import argparse, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for cand in (HERE / "ml_service" / "model", HERE):
    if (cand / "b3_infer.py").exists():
        sys.path.insert(0, str(cand)); break
import b3_infer  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(HERE / "smoke_requests.txt"))
    ap.add_argument("--model", default=None)
    a = ap.parse_args()
    card = a.model
    if not card:
        for c in (HERE / "ml_service/model/artifacts/b3_dev.json", HERE / "b3_dev.json"):
            if c.exists(): card = c; break
    if not card:
        sys.exit("model card not found; pass --model path/to/b3_dev.json")
    m = b3_infer.B3Model(card)
    rows = []
    for line in Path(a.file).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        exp, _, text = line.partition("|")
        exp, text = exp.strip().upper(), text.strip()
        r = m.predict(text)
        p = r["scores"]
        rows.append((exp, r["label"], p, text))
    print("model:", m.card["model_id"], "|", m.card["status"])
    print("%-3s %-7s %-6s %-6s %-6s  %s" % ("exp", "label", "normal", "sqli", "xss", "request"))
    for exp, lab, p, text in rows:
        print("%-3s %-7s %.3f  %.3f  %.3f   %s" % (exp, lab, p["normal"], p["sqli"], p["xss"], text[:60]))
    a_rows = [r for r in rows if r[0] == "A"]; b_rows = [r for r in rows if r[0] == "B"]
    miss = sum(1 for r in a_rows if r[1] == "normal"); fp = sum(1 for r in b_rows if r[1] != "normal")
    print("\nattack-style rated normal: %d/%d | benign rated attack: %d/%d" % (miss, len(a_rows), fp, len(b_rows)))
    print("Hand-picked fake set. Exploration only, not a measurement.")


if __name__ == "__main__":
    main()
