"""Classical P4 baselines for har3 (CPU). Writes runs/<UTC ts>_classical_<task>/.

Same provenance gates as the LLM runner: clean tree (data/, runs/ excepted) and, for
``--run-type confirmatory``, tag v0-prereg must exist and be an ancestor of HEAD.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import socket
from pathlib import Path

import yaml


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--task-cfg", type=Path, default=Path("configs/tasks/har3.yaml"))
    ap.add_argument("--run-type", required=True, choices=["instrument_validation", "confirmatory"])
    a = ap.parse_args(argv)

    import sklearn

    from sensorllm import baselines as B
    from sensorllm import runner as R
    from sensorllm.data.hapt import load_hapt

    R.check_run_type(a.run_type)
    sha, dirty = R.git_state()
    if dirty:
        raise SystemExit("git tree is dirty (data/ and runs/ excepted); commit before running")
    task = yaml.safe_load(a.task_cfg.read_text())
    cands, cap = list(task["classes"]), int(task["n_per_class"])
    items = [(gt, i) for gt in cands for i in range(1, cap + 1)]

    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d_%H%M%S")
    run_dir = R.REPO_ROOT / "runs" / f"{stamp}_classical_{a.task_cfg.stem}"
    run_dir.mkdir(parents=True, exist_ok=False)
    manifest = {
        "run_type": a.run_type, "citable": a.run_type == "confirmatory", "kind": "classical",
        "git_sha": sha, "git_dirty": dirty,
        "config_hashes": {"task_cfg": R.sha256_file(a.task_cfg)}, "task_cfg": str(a.task_cfg),
        "task": a.task_cfg.stem, "n_items": len(items), "hostname": socket.gethostname(),
        "sklearn": sklearn.__version__, "n_folds": B.N_FOLDS, "rf_seed": B.RF_SEED,
        "rf_trees": B.RF_TREES, "started_at": R._now(), "status": "running",
    }
    R._write_json(run_dir / "MANIFEST.json", manifest)

    data = load_hapt(Path(os.environ.get("SENSORLLM_DATA", R.REPO_ROOT / "data")) / "hapt")
    full = B.full_access(data, cands)
    full_by_key = {m: {(c, j): p for c, j, p in rows} for m, rows in full.items()}
    recs = []
    for gt, i in items:
        m = B.matched_access(data, gt, i, cands)
        for model, pred in m.items():
            recs.append({"access": "matched", "model": model, "gt": gt, "i": i, "pred": pred})
        for model, by_key in full_by_key.items():
            recs.append({"access": "full_cv", "model": model, "gt": gt, "i": i,
                         "pred": by_key[(gt, i)]})
    for r in recs:
        r["correct"] = r["pred"] == r["gt"]
    with (run_dir / "results.jsonl").open("w") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
        f.flush()
        os.fsync(f.fileno())

    acc: dict[str, dict] = {}
    for r in recs:
        k = f"{r['access']}/{r['model']}"
        a_ = acc.setdefault(k, {"n": 0, "correct": 0})
        a_["n"] += 1
        a_["correct"] += int(r["correct"])
    for a_ in acc.values():
        a_["accuracy"] = a_["correct"] / a_["n"]
    for model, rows in full.items():  # context: all segments of the candidate classes
        n_ok = sum(c == p for c, _, p in rows)
        acc[f"full_cv_all_segments/{model}"] = {"n": len(rows), "correct": n_ok,
                                                "accuracy": n_ok / len(rows)}
    manifest.update(status="complete", ended_at=R._now(), n_records=len(recs),
                    accuracy=acc, results_sha256=R.sha256_file(run_dir / "results.jsonl"))
    R._write_json(run_dir / "MANIFEST.json", manifest)
    print(run_dir)
    print(json.dumps(acc, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
