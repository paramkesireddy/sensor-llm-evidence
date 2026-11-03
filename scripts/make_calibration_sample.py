"""Draw a parser-calibration sample and the blind labeler worksheet.

Sets: ``--n 50 --run <har3>`` produced the original (superseded) 50-sample; the current
set is ``--n 60 --run <har3> --run <har2>`` (files suffixed ``_60``).

Stratification: joint strata run x arm x outcome (correct / incorrect / abstain, from the frozen
parser's stored pred), 50 slots allocated proportionally to stratum size by largest
remainder (ties broken by stratum order), records drawn without replacement within each
stratum, then the whole sample shuffled — all from ``numpy.random.default_rng(SEED)``.

Outputs (calibration/):
- sample_<N>.jsonl      opaque id + job key (run, arm, gt, i) + candidates + reply text.
                        The ONLY place the id -> job-key mapping lives. Committed.
- parser_labels[_<N>].jsonl id -> frozen-parser pred + stratum. Kept separate; NOT committed.
- worksheet[_<N>].md    blind view for labelers: id + full reply text only. Committed.
- answers_TEMPLATE[_<N>].txt  "001: " ...  Committed; filled copies are not.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import yaml

SEED = 20261103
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
    ap.add_argument("--run", type=Path, action="append", required=True)
    ap.add_argument("--n", type=int, default=50)
    a = ap.parse_args(argv)
    N = a.n
    sfx = "" if N == 50 else f"_{N}"  # the 50-set keeps its original (unsuffixed) names
    strata: dict[tuple, list[dict]] = {}
    cands: dict[str, list[str]] = {}
    for run in a.run:
        m = json.loads((run / "MANIFEST.json").read_text())
        cands[run.name] = list(yaml.safe_load(Path(m["task_cfg"]).read_text())["classes"])
        recs = [json.loads(x) for x in (run / "results.jsonl").read_text().splitlines() if x]
        for r in recs:
            r["_run"] = run.name
        for arm in dict.fromkeys(r["arm"] for r in recs):
            for oc in ("correct", "incorrect", "abstain"):
                members = [r for r in recs if r["arm"] == arm and outcome(r) == oc]
                if members:
                    strata[(run.name, arm, oc)] = members
    alloc = allocate({k: len(v) for k, v in strata.items()}, N)
    rng = np.random.default_rng(SEED)
    picked = []
    for k, members in strata.items():
        for j in sorted(rng.choice(len(members), alloc[k], replace=False)):
            picked.append((k, members[j]))
    picked = [picked[j] for j in rng.permutation(len(picked))]
    ids = [f"c{h:06x}" for h in rng.choice(16**6, len(picked), replace=False)]

    OUT.mkdir(exist_ok=True)
    with (OUT / f"sample_{N}.jsonl").open("w") as f, \
            (OUT / f"parser_labels{sfx}.jsonl").open("w") as g:
        for n, ((run_name, arm, oc), r), cid in zip(range(1, N + 1), picked, ids, strict=True):
            key = {"run": run_name, "arm": r["arm"], "gt": r["gt"], "i": r["i"]}
            f.write(json.dumps({"item": f"{n:03d}", "id": cid, **key,
                                "candidates": cands[run_name], "reply": r["reply"]}) + "\n")
            g.write(json.dumps({"item": f"{n:03d}", "id": cid, "parser_pred": r["pred"],
                                "stratum": [run_name, arm, oc]}) + "\n")
    w = ["# Parser-calibration worksheet", "",
         ("Read `calibration/LABELING_GUIDE.md` first. Label each reply independently; write "
         f"your answers in your own copy of `answers_TEMPLATE{sfx}.txt`."), ""]
    for n, ((k, r), cid) in enumerate(zip(picked, ids, strict=True), 1):
        if "~~~~" in r["reply"]:
            raise ValueError("reply contains the fence string")
        opts = " / ".join([*cands[k[0]], "ABSTAIN"])
        w += [f"## {n:03d} — ID {cid}", "", "~~~~text", r["reply"], "~~~~", "",
              f"ANSWER ({opts}): ______", ""]
    (OUT / f"worksheet{sfx}.md").write_text("\n".join(w))
    (OUT / f"answers_TEMPLATE{sfx}.txt").write_text(
        "".join(f"{n:03d}: \n" for n in range(1, N + 1)))
    print("allocation:", {f"{k[0]}/{k[1]}": v for k, v in alloc.items() if v})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
