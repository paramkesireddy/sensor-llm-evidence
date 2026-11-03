"""Cohen's kappa for the parser calibration — only once BOTH labelers have finished.

Usage: uv run python scripts/calibration_kappa.py [--n 60] answers_A.txt answers_B.txt
Refuses unless both files have exactly items 001..N, each label valid for its item (that
item's candidates or ABSTAIN, from calibration/sample_<N>.jsonl). Default N = 60.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

LINE = re.compile(r"^(\d{3}):\s*([A-Z_]*)\s*(?:#.*)?$")


def read_answers(path: Path, valid: dict[str, set[str]]) -> dict[str, str]:
    out = {}
    for ln in path.read_text().splitlines():
        if not ln.strip():
            continue
        m = LINE.match(ln.strip())
        if not m or m.group(1) not in valid or m.group(2) not in valid[m.group(1)]:
            raise SystemExit(f"{path}: incomplete or invalid line {ln!r} — not computing")
        out[m.group(1)] = m.group(2)
    if sorted(out) != sorted(valid):
        raise SystemExit(f"{path}: does not contain exactly items 001..{len(valid):03d}"
                         " — not computing")
    return out


def kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(a) | set(b)) / n**2
    return float("nan") if pe == 1 else (po - pe) / (1 - pe)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("answers", type=Path, nargs=2)
    a_ = ap.parse_args(argv)
    sfx = "" if a_.n == 50 else f"_{a_.n}"
    sample = [json.loads(x) for x in
              Path(f"calibration/sample_{a_.n}.jsonl").read_text().splitlines()]
    valid = {r["item"]: {*r["candidates"], "ABSTAIN"} for r in sample}
    ra, rb = (read_answers(p, valid) for p in a_.answers)
    items = sorted(ra)
    a, b = [ra[k] for k in items], [rb[k] for k in items]
    parser = {r["item"]: r["parser_pred"] or "ABSTAIN" for r in map(
        json.loads, Path(f"calibration/parser_labels{sfx}.jsonl").read_text().splitlines())}
    p = [parser[k] for k in items]
    n = len(items)
    print(f"human-human: agreement {sum(x == y for x, y in zip(a, b, strict=True))}/{n}, "
          f"Cohen's kappa {kappa(a, b):.3f}")
    for name, h in (("A", a), ("B", b)):
        print(f"parser vs {name}: agreement {sum(x == y for x, y in zip(h, p, strict=True))}"
              f"/{n}, kappa {kappa(h, p):.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
