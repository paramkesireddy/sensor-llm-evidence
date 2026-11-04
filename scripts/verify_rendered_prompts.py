"""Re-render a run's prompts with the harness's own arm functions and compare to what was served.

Usage: uv run python scripts/verify_rendered_prompts.py --run runs/<dir> [--arm A ...] [--show K]

For every record of the selected arms (default: all), re-renders the prompt from
(arm, gt, i) with the per-job seed and checks: sha256(rendered) == stored prompt_sha256
== sha256(stored prompt), and rendered meta == stored meta. Prints a per-arm count and
exits 1 on any mismatch. Read-only: no generation, nothing written. ``--show K`` prints,
for each donor class of a donor arm (or each gt otherwise), up to K records from distinct
prompts with their verbatim reply and the parser's label, for manual inspection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import yaml

from sensorllm import runner as R
from sensorllm.analysis.tables import DONOR_ARMS
from sensorllm.data.hapt import load_hapt

REPO = Path(__file__).resolve().parents[1]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--arm", action="append", default=None)
    ap.add_argument("--show", type=int, default=0)
    a = ap.parse_args(argv)
    m = json.loads((a.run / "MANIFEST.json").read_text())
    cands = yaml.safe_load(Path(m["task_cfg"]).read_text())["classes"]
    data = load_hapt(Path(os.environ.get("SENSORLLM_DATA", REPO / "data")) / "hapt")
    recs = [json.loads(ln) for ln in (a.run / "results.jsonl").read_text().splitlines() if ln]
    recs = [r for r in recs if a.arm is None or r["arm"] in a.arm]
    bad = 0
    per: dict[str, list[int]] = {}
    for r in recs:
        rng = np.random.default_rng(R.job_seed(r["arm"], r["gt"], r["i"]))
        p, meta = R.ARMS[r["arm"]](data, r["gt"], r["i"], cands, rng)
        sha = hashlib.sha256(p.encode()).hexdigest()
        ok = (sha == r["prompt_sha256"] == hashlib.sha256(r["prompt"].encode()).hexdigest()
              and meta == r["meta"])
        c = per.setdefault(r["arm"], [0, 0])
        c[0] += ok
        c[1] += 1
        bad += not ok
    for arm, (k, n) in per.items():
        print(f"{arm}: re-rendered sha256 + meta identical to stored for {k}/{n}")
    if a.show:
        for arm in per:
            key = DONOR_ARMS.get(arm)
            groups: dict[str, dict[str, dict]] = {}
            for r in recs:
                if r["arm"] == arm:
                    g = r["meta"][key] if key else r["gt"]
                    groups.setdefault(g, {}).setdefault(r["prompt_sha256"], r)
            for g, by in groups.items():
                for r in list(by.values())[: a.show]:
                    print(f"===== {arm} {'donor' if key else 'gt'}={g} gt={r['gt']} i={r['i']} "
                          f"user={r['user']} meta={r['meta']} sha={r['prompt_sha256'][:12]} "
                          f"PARSED={r['pred']} abstain={r['abstain']}")
                    print(r["reply"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
