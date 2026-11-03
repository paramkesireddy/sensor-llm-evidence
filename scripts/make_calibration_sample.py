"""Draw the 50-reply parser-calibration sample and the blind labeler worksheet.

Stratification: joint strata arm x outcome (correct / incorrect / abstain, from the frozen
parser's stored pred), 50 slots allocated proportionally to stratum size by largest
remainder (ties broken by stratum order), records drawn without replacement within each
stratum, then the whole sample shuffled — all from ``numpy.random.default_rng(SEED)``.

Outputs (calibration/):
- sample_50.jsonl       opaque id + job key (run, arm, gt, i) + candidates + reply text.
                        The ONLY place the id -> job-key mapping lives. Committed.
- parser_labels.jsonl   id -> frozen-parser pred + stratum. Kept separate; NOT committed.
- worksheet.md          blind view for labelers: id + full reply text only. Committed.
- answers_TEMPLATE.txt  "001: " ... "050: ". Committed; filled copies are not.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

SEED = 20261103
N = 50
CANDS = ["LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"]
OUT = Path("calibration")


def outcome(r: dict) -> str:
    return "abstain" if r["pred"] is None else "correct" if r["correct"] else "incorrect"


def allocate(sizes: dict[tuple, int], n: int) -> dict[tuple, int]:
    total = sum(sizes.values())
    quota = {k: n * s / total for k, s in sizes.items()}
    alloc = {k: int(q) for k, q in quota.items()}
    order = sorted(sizes, key=lambda k: -(quota[k] - alloc[k]))  # stable: stratum order
    for k in order[: n - sum(alloc.values())]:
        alloc[k] += 1
    return alloc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", type=Path, required=True)
    a = ap.parse_args(argv)
    recs = [json.loads(x) for x in (a.run / "results.jsonl").read_text().splitlines() if x]
    arms = list(dict.fromkeys(r["arm"] for r in recs))
    strata: dict[tuple, list[dict]] = {}
    for arm in arms:
        for oc in ("correct", "incorrect", "abstain"):
            members = [r for r in recs if r["arm"] == arm and outcome(r) == oc]
            if members:
                strata[(arm, oc)] = members
    alloc = allocate({k: len(v) for k, v in strata.items()}, N)
    rng = np.random.default_rng(SEED)
    picked = []
    for k, members in strata.items():
        for j in sorted(rng.choice(len(members), alloc[k], replace=False)):
            picked.append((k, members[j]))
    picked = [picked[j] for j in rng.permutation(len(picked))]
    ids = [f"c{h:06x}" for h in rng.choice(16**6, len(picked), replace=False)]

    OUT.mkdir(exist_ok=True)
    with (OUT / "sample_50.jsonl").open("w") as f, (OUT / "parser_labels.jsonl").open("w") as g:
        for n, ((arm, oc), r), cid in zip(range(1, N + 1), picked, ids, strict=True):
            key = {"run": a.run.name, "arm": r["arm"], "gt": r["gt"], "i": r["i"]}
            f.write(json.dumps({"item": f"{n:03d}", "id": cid, **key, "candidates": CANDS,
                                "reply": r["reply"]}) + "\n")
            g.write(json.dumps({"item": f"{n:03d}", "id": cid, "parser_pred": r["pred"],
                                "stratum": [arm, oc]}) + "\n")
    w = ["# Parser-calibration worksheet", "",
         ("Read `calibration/LABELING_GUIDE.md` first. Label each reply independently; write "
         "your answers in your own copy of `answers_TEMPLATE.txt`."), ""]
    for n, ((_k, r), cid) in enumerate(zip(picked, ids, strict=True), 1):
        if "~~~~" in r["reply"]:
            raise ValueError("reply contains the fence string")
        w += [f"## {n:03d} — ID {cid}", "", "~~~~text", r["reply"], "~~~~", "",
              "ANSWER (LAYING / WALKING_UPSTAIRS / LIE_TO_SIT / ABSTAIN): ______", ""]
    (OUT / "worksheet.md").write_text("\n".join(w))
    (OUT / "answers_TEMPLATE.txt").write_text("".join(f"{n:03d}: \n" for n in range(1, N + 1)))
    print("allocation:", {f"{k[0]}/{k[1]}": v for k, v in alloc.items() if v})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
