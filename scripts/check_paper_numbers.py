"""Verify every traced number in paper/main.tex against paper/numbers.json.

Convention in main.tex: one or more comment lines

    % num: <numbers.json key> | <run dir> | <fmt>

immediately above the line that prints the value(s). ``<key>`` may be a sum ``k1 + k2``.
fmt: pct (100*v, 1 dp; default for floats), pct0 (100*v, 0 dp), p3 / p4 (3 / 4 dp, no
leading zero allowed: ".004" and "0.004" both accepted), int, str (verbatim).
Checks: key exists; run dir equals numbers.json's source for that key; the formatted value
occurs in the next non-comment line (after normalising $-$, \\%, ~ and TeX spacing).
Also fails on an unescaped % followed by text on a non-comment line (a verdict string
containing '%' would otherwise be silently truncated by LaTeX). Exits 1 on any failure.
Table rows are traced row by row with the same convention.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

NUM = re.compile(r"^\s*%\s*num:\s*(.+?)\s*\|\s*(\S+)\s*\|\s*(\w+)\s*$")


def norm(s: str) -> str:
    for a, b in (("$-$", "-"), ("$+$", "+"), ("\\%", "%"), ("~", " "), ("\\,", ""),
                 ("{", ""), ("}", ""), ("\\textless{}", "<"), ("\\textgreater{}", ">")):
        s = s.replace(a, b)
    return s


def fmt(v, f: str) -> list[str]:
    if f == "str":
        return [str(v)]
    if f == "int":
        return [str(int(v))]
    if f == "pct":
        return [f"{100 * v:.1f}"]
    if f == "pct0":
        return [f"{100 * v:.0f}"]
    if f in ("p3", "p4"):
        s = f"{v:.{f[1]}f}"
        return [s, s.lstrip("0") if s.startswith("0.") else s]
    raise ValueError(f"unknown fmt {f}")


def main(argv: list[str]) -> int:
    tex = Path(argv[0] if argv else "paper/main.tex").read_text().splitlines()
    d = json.loads(Path(argv[1] if len(argv) > 1 else "paper/numbers.json").read_text())
    nums, src = d["numbers"], d["sources"]
    pending, bad, ok = [], 0, 0
    for ln_no, ln in enumerate(tex, 1):
        if not ln.lstrip().startswith("%") and re.search(r"(?<!\\)%\s*\S", ln):
            print(f"L{ln_no}: unescaped % followed by text (LaTeX would drop it): {ln.strip()[:90]}")
            bad += 1
        m = NUM.match(ln)
        if m:
            pending.append((ln_no, *m.groups()))
            continue
        if ln.lstrip().startswith("%") or not pending:
            continue
        line = norm(ln)
        for c_no, expr, run, f in pending:
            keys = [k.strip() for k in expr.split(" + ")]
            miss = [k for k in keys if k not in nums]
            if miss:
                print(f"L{c_no}: missing key(s) {miss}")
                bad += 1
                continue
            runs = {src[nums[k]["run"]]["run_dir"] for k in keys}
            if runs != {run}:
                print(f"L{c_no}: run dir {run} != numbers.json {sorted(runs)}")
                bad += 1
                continue
            vals = [nums[k]["value"] for k in keys]
            v = vals[0] if len(vals) == 1 else sum(vals)
            cands = fmt(v, f)
            if not any(norm(c) in line for c in cands):
                print(f"L{c_no}: {expr} = {cands[0]!r} not found on L{ln_no}: {ln.strip()[:90]}")
                bad += 1
            else:
                ok += 1
        pending = []
    print(f"traced numbers verified: {ok}; failures: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
