"""Tensor-parallel launcher for the Qwen2.5-32B confirmatory runs (PI scope change 2026-11-06).

Usage (from the launcher worktree; stdlib only):
  SENSORLLM_DATA=... HF_HOME=... LAUNCHER_MIRROR_RUNS=<main checkout>/runs \
  nohup setsid python3 -I scripts/tp_launcher.py > /dev/null 2>&1 &
Log: ../launcher_logs/tp_launcher.log (outside the repo); per-run console logs beside it.

Card selection, immediately before each launch (audit/DEVIATIONS.md, 2026-11-06):
- GPU 3 is never used. If two cards each have >= 55 GiB free -> TP=2 on those two (most free first);
  otherwise TP=4 on the four cards with the most free memory.
- Per-card reservation must leave >= 10 GiB free for others: gpu_memory_utilization =
  floor_to_0.01( min over chosen cards of (free - 10 GiB) / total ), capped at 0.85.
- Fit rule: util * total >= weights/TP + 3 GiB runtime overhead + 4 GiB minimum KV cache on the
  tightest card (weights: 61.0 GiB bf16, i.e. 65.5 GB). If it does not fit: no launch; log the state
  and re-check every 20 min.
Queue: qwen32b har3, then har2 (same arms/items as every other model), each re-selecting cards.
A task with a complete qwen32b run already present is skipped; any other existing qwen32b run for
the task stops the launcher for the operator (no automatic resume after a failure).
Failure: any non-zero exit, non-complete status, or OOM/CUDA error text in the run log stops the
launcher immediately (no retry on any card) and logs ABORT. New run dirs are mirrored (copied,
never overwritten) into LAUNCHER_MIRROR_RUNS.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LOGDIR = REPO.parent / "launcher_logs"
LOG = LOGDIR / "tp_launcher.log"
NEVER = {3}
GIB = 1024  # MiB per GiB
RESERVE_GIB = 10.0
WEIGHTS_GIB = 61.0
OVERHEAD_GIB = 3.0
KV_MIN_GIB = 4.0
TP2_FREE_GIB = 55.0
POLL_S = 1200
ARMS = {"har3": (("their_full,their_full_perm,demos_only,demos_only_heldout,demos_only_shuffled,"
                  "seq_stats,stats_only,seq_only,conflict_stats,conflict_seq,consistent_swap"), 58),
        "har2": (("gtfirst_full,randorder_full,seq_stats_rand,conflict_stats_rand,"
                  "conflict_seq_rand"), 100)}
QUEUE = [("qwen32b", "har3"), ("qwen32b", "har2")]
FAIL = ("out of memory", "outofmemory", "cuda error", "cudaerror", "nccl error", "ncclerror",
        "no available memory for the cache blocks", "insufficient memory", "engine core initialization failed")
MIRROR = os.environ.get("LAUNCHER_MIRROR_RUNS")


def log(msg: str) -> None:
    with open(LOG, "a") as f:
        f.write(f"{datetime.now(UTC).isoformat(timespec='seconds')} {msg}\n")


def gpus() -> dict[int, tuple[int, int, int]]:
    """index -> (free MiB, total MiB, util %)."""
    out = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.free,memory.total,utilization.gpu",
                          "--format=csv,noheader,nounits"], capture_output=True, text=True,
                         check=True).stdout
    return {int(a): (int(b), int(c), int(d)) for a, b, c, d in
            (x.split(", ") for x in out.strip().splitlines())}


def select(state: dict[int, tuple[int, int, int]]) -> dict:
    """Card choice + utilization + fit decision (pure; unit-tested)."""
    cand = sorted((g for g in state if g not in NEVER), key=lambda g: -state[g][0])
    big = [g for g in cand if state[g][0] >= TP2_FREE_GIB * GIB]
    chosen = big[:2] if len(big) >= 2 else cand[:4]
    tp = len(chosen)
    util = min((state[g][0] - RESERVE_GIB * GIB) / state[g][1] for g in chosen)
    util = min(0.85, math.floor(util * 100) / 100)
    tight_total = min(state[g][1] for g in chosen) / GIB
    budget = util * tight_total
    need = WEIGHTS_GIB / tp + OVERHEAD_GIB + KV_MIN_GIB
    return {"tp": tp, "gpus": chosen, "util": util, "budget_gib": round(budget, 2),
            "need_gib": round(need, 2), "fits": util > 0 and budget >= need,
            "free_gib": {g: round(state[g][0] / GIB, 1) for g in chosen}}


def dirty() -> bool:
    st = subprocess.run(["git", "status", "--porcelain", "--", ".", ":(exclude)data",
                         ":(exclude)runs"], cwd=REPO, capture_output=True, text=True,
                        check=True).stdout
    return bool(st.strip())


def existing(model: str, task: str) -> list[Path]:
    roots = [REPO / "runs"] + ([Path(MIRROR)] if MIRROR else [])
    return sorted({d for r in roots if r.exists() for d in r.glob(f"*_{model}_{task}_confirmatory")},
                  key=lambda d: d.name)


def mirror(run_dir: Path) -> None:
    if not MIRROR:
        return
    dst = Path(MIRROR) / run_dir.name
    if dst.exists():
        log(f"MIRROR refused: {dst} exists (runs/ is append-only)")
        return
    shutil.copytree(run_dir, dst)
    log(f"MIRROR {run_dir.name} -> {dst}")


def main() -> int:
    LOGDIR.mkdir(exist_ok=True)
    (LOGDIR / "tp_launcher.pid").write_text(str(os.getpid()))
    data = os.environ.get("SENSORLLM_DATA")
    if not data or not (Path(data) / "hapt").exists():
        log(f"ABORT SENSORLLM_DATA unset or has no hapt/ ({data!r})")
        return 5
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True,
                          check=True).stdout.strip()
    log(f"START pid={os.getpid()} repo={REPO} head={head[:12]} mirror={MIRROR} queue={QUEUE}")
    for model, task in QUEUE:
        prior = existing(model, task)
        if prior:
            st = [json.loads((d / "MANIFEST.json").read_text()).get("status") for d in prior]
            if "complete" in st:
                log(f"SKIP {model}/{task}: complete run present ({prior[st.index('complete')].name})")
                continue
            log(f"STOP {model}/{task}: non-complete run(s) present {[(d.name, s) for d, s in zip(prior, st, strict=True)]}; "
                "operator decides (resume with scripts/run.py --resume)")
            return 6
        while True:
            if dirty():
                log("tree dirty outside runs/ and data/; waiting 60 s")
                time.sleep(60)
                continue
            state = gpus()
            sel = select(state)
            snap = " ".join(f"{g}:{f / GIB:.1f}GiB/{u}%" for g, (f, _, u) in sorted(state.items()))
            if not sel["fits"]:
                log(f"NO-FIT {model}/{task}: TP={sel['tp']} gpus={sel['gpus']} util={sel['util']} "
                    f"budget={sel['budget_gib']}GiB < need={sel['need_gib']}GiB [{snap}]; re-check in {POLL_S}s")
                time.sleep(POLL_S)
                continue
            break
        before = set((REPO / "runs").iterdir())
        arms, n = ARMS[task]
        g = ",".join(str(x) for x in sel["gpus"])
        cmd = ["uv", "run", "python", "scripts/run.py", "--model-cfg", f"configs/models/{model}.yaml",
               "--task-cfg", f"configs/tasks/{task}.yaml", "--arms", arms, "--items", str(n),
               "--run-type", "confirmatory", "--gpus", g, "--gpu-mem-util", str(sel["util"])]
        if sel["tp"] != 4:
            cmd += ["--tensor-parallel-size", str(sel["tp"])]
        runlog = LOGDIR / f"{model}_{task}_tp{sel['tp']}_{datetime.now(UTC):%Y%m%dT%H%MZ}.log"
        log(f"LAUNCH {model}/{task} TP={sel['tp']} gpus={g} util={sel['util']} "
            f"free_gib={sel['free_gib']} budget={sel['budget_gib']}GiB need={sel['need_gib']}GiB "
            f"log={runlog.name} [{snap}]")
        with open(runlog, "w") as f:
            rc = subprocess.run(cmd, cwd=REPO, stdout=f, stderr=subprocess.STDOUT,
                                check=False).returncode
        text = runlog.read_text(errors="replace").lower()
        new = sorted(set((REPO / "runs").iterdir()) - before)
        status = None
        if new:
            status = json.loads((new[-1] / "MANIFEST.json").read_text()).get("status")
            mirror(new[-1])
        hit = next((s for s in FAIL if s in text), None)
        if hit or rc != 0 or status != "complete":
            log(f"ABORT {model}/{task} rc={rc} status={status} error_text={hit!r} "
                f"dir={new[-1].name if new else None}; launcher stopped (no retry) — PI to reassess")
            return 3 if hit else 2
        log(f"EXIT {model}/{task} rc=0 dir={new[-1].name} status=complete")
    log("queue complete")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001 — log and stop, never retry
        log(f"ABORT launcher exception {type(e).__name__}: {e}")
        sys.exit(4)
