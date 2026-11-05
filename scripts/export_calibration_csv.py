"""Export the blind human-labeling worksheet as CSV: calibration/worksheet_A.csv + worksheet_B.csv.

Usage: uv run python scripts/export_calibration_csv.py \
           --census-run runs/20261103_211129_mistral7b_har3_confirmatory

Items (75 = 60 + 15, disjoint; asserted):
- the 60-reply stratified sample, calibration/sample_60.jsonl (its opaque ids are kept);
- the abstention census: EVERY record of --census-run whose frozen-parser pred is an
  abstention (``abstain`` true). New opaque ids are drawn like the sampler's
  (``c%06x``, numpy default_rng(SEED), no collision with the 60).
All 75 rows are shuffled together (same rng), so census rows are not identifiable by
position or id range.

Columns: item_id, task, candidate_labels, reply_text, human_label (empty). The file holds
NO parser output, NO ground truth, NO arm, run or item key. candidate_labels is the task's
fixed class list (configs/tasks/*.yaml order, the same for every item of a task) plus
ABSTAIN, as on worksheet_60.md's ANSWER lines. reply_text is the complete stored reply,
byte-for-byte (asserted by reading the CSV back).

CSV format for Excel / Google Sheets: UTF-8 with BOM, every field quoted, embedded quotes
doubled, CRLF row ends (newlines inside a reply stay inside its quoted cell). No reply
begins with = + - @ (asserted; such a cell would be read as a formula).

The id -> job-key mapping goes to calibration/key_75.jsonl (labelers must not open it, like
sample_*.jsonl). worksheet_A.csv and worksheet_B.csv are byte-identical (asserted).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path

import numpy as np
import yaml

SEED = 20261105
OUT = Path("calibration")
TASK = {"har3": "HAR-3cls", "har2": "HAR-2cls"}
COLS = ["item_id", "task", "candidate_labels", "reply_text", "human_label"]


def task_of(run_name: str) -> str:
    return next(t for t in TASK if f"_{t}_" in run_name)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--census-run", type=Path, required=True)
    a = ap.parse_args(argv)
    classes = {t: yaml.safe_load(Path(f"configs/tasks/{t}.yaml").read_text())["classes"]
               for t in TASK}

    items = []
    for s in map(json.loads, (OUT / "sample_60.jsonl").read_text().splitlines()):
        t = task_of(s["run"])
        if list(s["candidates"]) != classes[t]:
            raise SystemExit(f"{s['id']}: candidates differ from configs/tasks/{t}.yaml")
        items.append({"id": s["id"], "source": "sample_60", "sample_item": s["item"],
                      "run": s["run"], "arm": s["arm"], "gt": s["gt"], "i": s["i"],
                      "task": t, "reply": s["reply"]})
    keys60 = {(x["run"], x["arm"], x["gt"], int(x["i"])) for x in items}

    run = a.census_run.name
    census = [r for r in map(json.loads, (a.census_run / "results.jsonl").read_text().splitlines())
              if r["abstain"]]
    if any((run, r["arm"], r["gt"], int(r["i"])) in keys60 for r in census):
        raise SystemExit("census overlaps the 60-sample")
    rng = np.random.default_rng(SEED)
    used = {x["id"] for x in items}
    new_ids = [f"c{h:06x}" for h in rng.choice(16**6, len(census) + len(used), replace=False)]
    new_ids = [x for x in new_ids if x not in used][: len(census)]
    for r, cid in zip(census, new_ids, strict=True):
        items.append({"id": cid, "source": "abstention_census", "sample_item": None,
                      "run": run, "arm": r["arm"], "gt": r["gt"], "i": r["i"],
                      "task": task_of(run), "reply": r["reply"]})
    items = [items[j] for j in rng.permutation(len(items))]
    if len({x["id"] for x in items}) != len(items):
        raise SystemExit("duplicate item_id")

    for x in items:
        if x["reply"][:1] in ("=", "+", "-", "@"):
            raise SystemExit(f"{x['id']}: reply starts with a formula character")
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    w.writerow(COLS)
    for x in items:
        w.writerow([x["id"], TASK[x["task"]], " / ".join([*classes[x["task"]], "ABSTAIN"]),
                    x["reply"], ""])
    data = buf.getvalue().encode("utf-8-sig")
    for name in ("worksheet_A.csv", "worksheet_B.csv"):
        (OUT / name).write_bytes(data)
    if (OUT / "worksheet_A.csv").read_bytes() != (OUT / "worksheet_B.csv").read_bytes():
        raise SystemExit("A and B differ")

    back = list(csv.DictReader(io.StringIO((OUT / "worksheet_A.csv").read_text("utf-8-sig"),
                                           newline="")))
    if [r["reply_text"] for r in back] != [x["reply"] for x in items]:
        raise SystemExit("read-back reply_text differs from the stored replies")
    if any(r["human_label"] for r in back) or list(back[0]) != COLS:
        raise SystemExit("read-back columns wrong")

    (OUT / "key_75.jsonl").write_text("".join(json.dumps(
        {k: x[k] for k in ("id", "source", "sample_item", "run", "arm", "gt", "i")}) + "\n"
        for x in items))
    print(f"wrote calibration/worksheet_A.csv, worksheet_B.csv ({len(items)} rows: "
          f"{sum(x['source'] == 'sample_60' for x in items)} sample_60 + "
          f"{sum(x['source'] == 'abstention_census' for x in items)} census), key_75.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
