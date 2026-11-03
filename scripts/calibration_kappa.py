"""Cohen's kappa for the parser calibration — only once BOTH labelers have finished.

Usage: uv run python scripts/calibration_kappa.py calibration/answers_A.txt calibration/answers_B.txt
Refuses unless both files have exactly items 001..050 with a valid label each.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

LABELS = {"LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT", "ABSTAIN"}
LINE = re.compile(r"^(\d{3}):\s*([A-Z_]*)\s*(?:#.*)?$")


def read_answers(path: Path) -> dict[str, str]:
    out = {}
    for ln in path.read_text().splitlines():
        if not ln.strip():
            continue
        m = LINE.match(ln.strip())
        if not m or m.group(2) not in LABELS:
            raise SystemExit(f"{path}: incomplete or invalid line {ln!r} — not computing")
        out[m.group(1)] = m.group(2)
    if sorted(out) != [f"{n:03d}" for n in range(1, 51)]:
        raise SystemExit(f"{path}: does not contain exactly items 001..050 — not computing")
    return out


def kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in LABELS) / n**2
    return float("nan") if pe == 1 else (po - pe) / (1 - pe)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(__doc__)
    ra, rb = (read_answers(Path(p)) for p in argv)
    items = sorted(ra)
    a, b = [ra[k] for k in items], [rb[k] for k in items]
    parser = {r["item"]: r["parser_pred"] or "ABSTAIN" for r in map(
        json.loads, Path("calibration/parser_labels.jsonl").read_text().splitlines())}
    p = [parser[k] for k in items]
    print(f"human-human: agreement {sum(x == y for x, y in zip(a, b, strict=True))}/50, "
          f"Cohen's kappa {kappa(a, b):.3f}")
    for name, h in (("A", a), ("B", b)):
        print(f"parser vs {name}: agreement {sum(x == y for x, y in zip(h, p, strict=True))}/50,"
              f" kappa {kappa(h, p):.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
