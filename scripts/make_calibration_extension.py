"""Draw the A4(a) extended calibration sample and its blind CSV worksheets (45 rows).

Usage: uv run python scripts/make_calibration_extension.py

Implements prereg/AMENDMENTS.md A4(a) exactly: per model (qwen7b, llama8b, qwen14b; HAR-3cls
and HAR-2cls pooled), 10 first-mention-divergent + 5 non-divergent answered replies with
quotas divergent conflict 4 / ablated 3 / full 3 and non-divergent 2 / 2 / 1. Divergence uses
the existing diagnostic ``sensorllm.analysis.tables.first_mention`` against the STORED parser
pred (no S2 score is computed). Uniform draw without replacement within each (model, stratum,
group) pool, numpy default_rng(SEED), pools visited model x stratum x group in A4's order,
records in run-file order; then the 45 rows are shuffled with the same generator. A pool
smaller than its quota is taken whole and the shortfall printed.

Outputs (calibration/):
- ext45_worksheet_A.csv, ext45_worksheet_B.csv  blind, byte-identical; columns item_id, task,
  candidate_labels, reply_text, human_label (empty). No parser/S2 output, gt, arm, run,
  model or divergence flag.
- key_ext45.jsonl  item_id -> run, arm, gt, i, model, arm group, stratum. Labelers must not
  open it.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import numpy as np
import yaml

from sensorllm.analysis.calibration import read_csv
from sensorllm.analysis.tables import first_mention

SEED = 20261106
OUT = Path("calibration")
RUNS = {"qwen7b": ["20261103_235056_qwen7b_har3_confirmatory",
                   "20261104_001138_qwen7b_har2_confirmatory"],
        "llama8b": ["20261104_021841_llama8b_har3_confirmatory",
                    "20261104_024657_llama8b_har2_confirmatory"],
        "qwen14b": ["20261104_131516_qwen14b_har3_confirmatory",
                    "20261104_141829_qwen14b_har2_confirmatory"]}
GROUP = {**dict.fromkeys(["conflict_stats", "conflict_seq", "conflict_stats_rand",
                          "conflict_seq_rand", "consistent_swap"], "conflict"),
         **dict.fromkeys(["seq_stats", "stats_only", "seq_only", "seq_stats_rand", "demos_only",
                          "demos_only_heldout", "demos_only_shuffled"], "ablated"),
         **dict.fromkeys(["their_full", "their_full_perm", "gtfirst_full", "randorder_full"],
                         "full")}
QUOTA = {"divergent": {"conflict": 4, "ablated": 3, "full": 3},
         "non_divergent": {"conflict": 2, "ablated": 2, "full": 1}}
TASK = {"har3": "HAR-3cls", "har2": "HAR-2cls"}
COLS = ["item_id", "task", "candidate_labels", "reply_text", "human_label"]


def main() -> int:
    classes = {t: yaml.safe_load(Path(f"configs/tasks/{t}.yaml").read_text())["classes"]
               for t in TASK}
    rng = np.random.default_rng(SEED)
    picked = []
    for model, runs in RUNS.items():
        pools: dict[tuple[str, str], list[dict]] = {}
        for run in runs:
            task = next(t for t in TASK if f"_{t}_" in run)
            for ln in (Path("runs") / run / "results.jsonl").read_text().splitlines():
                r = json.loads(ln)
                if r["pred"] is None:
                    continue  # parser abstentions are not drawn (A4(a))
                if r["arm"] not in GROUP:
                    raise SystemExit(f"arm {r['arm']} has no A4 group")
                st = ("divergent" if first_mention(r["reply"], classes[task]) != r["pred"]
                      else "non_divergent")
                r.update(_run=run, _task=task, _model=model, _group=GROUP[r["arm"]], _stratum=st)
                pools.setdefault((st, GROUP[r["arm"]]), []).append(r)
        for st in ("divergent", "non_divergent"):
            for g in ("conflict", "ablated", "full"):
                pool, q = pools.get((st, g), []), QUOTA[st][g]
                if len(pool) < q:
                    print(f"SHORTFALL {model} {st} {g}: pool {len(pool)} < quota {q}")
                take = sorted(rng.choice(len(pool), min(q, len(pool)), replace=False))
                picked += [pool[j] for j in take]
    picked = [picked[j] for j in rng.permutation(len(picked))]
    used = {r["item_id"] for r in read_csv(OUT / "worksheet_A.csv")}
    ids = [f"c{h:06x}" for h in rng.choice(16**6, len(picked) + len(used), replace=False)]
    ids = [x for x in ids if x not in used][: len(picked)]

    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    w.writerow(COLS)
    for r, cid in zip(picked, ids, strict=True):
        if r["reply"][:1] in ("=", "+", "-", "@"):
            raise SystemExit(f"{cid}: reply starts with a formula character")
        w.writerow([cid, TASK[r["_task"]], " / ".join([*classes[r["_task"]], "ABSTAIN"]),
                    r["reply"], ""])
    data = buf.getvalue().encode("utf-8-sig")
    for n in ("A", "B"):
        (OUT / f"ext45_worksheet_{n}.csv").write_bytes(data)
    back = read_csv(OUT / "ext45_worksheet_A.csv")
    if [b["reply_text"] for b in back] != [r["reply"] for r in picked] or list(back[0]) != COLS:
        raise SystemExit("read-back mismatch")
    (OUT / "key_ext45.jsonl").write_text("".join(json.dumps(
        {"id": cid, "model": r["_model"], "run": r["_run"], "arm": r["arm"], "gt": r["gt"],
         "i": r["i"], "group": r["_group"], "stratum": r["_stratum"]}) + "\n"
        for r, cid in zip(picked, ids, strict=True)))
    print(f"wrote {len(picked)} rows: calibration/ext45_worksheet_A.csv, ext45_worksheet_B.csv, "
          "key_ext45.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
