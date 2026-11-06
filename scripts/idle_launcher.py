"""Nightly idle-GPU launcher for the Qwen2.5-32B confirmatory runs (PI ruling 2026-11-05).

Usage (detached; stdlib only):
  nohup setsid python3 -I scripts/idle_launcher.py > /dev/null 2>&1 &
Log:  ../launcher_logs/idle_launcher.log (outside the repo and the session scratchpad);
      per-run console logs beside it. PID in ../launcher_logs/idle_launcher.pid.

Rules (PI, unchanged): a card is used only if FULLY idle — memory.used < 1 GiB AND
utilization.gpu == 0 on two samples 60 s apart; default gpu_memory_utilization 0.85 (no
override passed); one GPU per run (no tensor parallel); bf16 as pinned in
configs/models/qwen32b.yaml (no quantization); GPU 3 is never used.

Windows: launches only during 22:00-07:00 ET nights through Sun 2026-11-08 (last night ends
Mon 2026-11-09 07:00 ET). ET is EST (UTC-5) on all these dates. A run is LAUNCHED only in the
first part of a window (22:00-04:00 ET) so it can finish inside it; a run already going at
07:00 ET is not killed. Queue: qwen32b har3, then qwen32b har2 (same arms/items as every
other model's runs).

Worktree mode (2026-11-06; audit/DEVIATIONS.md): the launcher runs from a dedicated git worktree
(../sle-launcher-wt, detached at a fixed commit) so paper edits in the main checkout can never dirty
its tree; runs record that worktree's HEAD SHA. Environment: SENSORLLM_DATA must point at the main
checkout's data/ (data is untracked; no symlink, which would dirty the tree), HF_HOME at the project
cache. If LAUNCHER_MIRROR_RUNS is set, every new run directory is copied (never overwritten) into that
directory, i.e. the main checkout's append-only runs/, where it is committed.

Failure: any non-zero exit, any run that ends without status "complete", or any CUDA / vLLM
out-of-memory text in the run log stops the launcher immediately (no retry on that or any
other card) and logs ABORT, for the PI to reassess. The launcher waits while the tree is
dirty outside runs/ and data/ (confirmatory provenance).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LOGDIR = REPO.parent / "launcher_logs"
NEVER = {3}
POLL_S = 600
NIGHTS = ["2026-11-06", "2026-11-07", "2026-11-08", "2026-11-09"]  # UTC date each night ends
WINDOWS = [(datetime.fromisoformat(f"{d}T03:00:00+00:00"),   # 22:00 ET previous evening
            datetime.fromisoformat(f"{d}T09:00:00+00:00"),   # 04:00 ET: last launch
            datetime.fromisoformat(f"{d}T12:00:00+00:00"))   # 07:00 ET: window end
           for d in NIGHTS]
FINAL = WINDOWS[-1][2]
ARMS = {"har3": (("their_full,their_full_perm,demos_only,demos_only_heldout,demos_only_shuffled,"
                  "seq_stats,stats_only,seq_only,conflict_stats,conflict_seq,consistent_swap"), 58),
        "har2": (("gtfirst_full,randorder_full,seq_stats_rand,conflict_stats_rand,"
                  "conflict_seq_rand"), 100)}
QUEUE = [("qwen32b", "har3"), ("qwen32b", "har2")]
OOM = ("out of memory", "outofmemory", "cuda error: out of memory",
       "no available memory for the cache blocks", "insufficient memory")


def log(msg: str) -> None:
    with open(LOGDIR / "idle_launcher.log", "a") as f:
        f.write(f"{datetime.now(UTC).isoformat(timespec='seconds')} {msg}\n")


def gpus() -> dict[int, tuple[int, int]]:
    out = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.used,utilization.gpu",
                          "--format=csv,noheader,nounits"], capture_output=True, text=True,
                         check=True).stdout
    return {int(a): (int(b), int(c)) for a, b, c in
            (x.split(", ") for x in out.strip().splitlines())}


def idle_card() -> int | None:
    first = {g for g, (mem, util) in gpus().items() if g not in NEVER and mem < 1024 and util == 0}
    if not first:
        return None
    time.sleep(60)
    second = {g for g, (mem, util) in gpus().items() if mem < 1024 and util == 0}
    both = sorted(first & second)
    return both[0] if both else None


def dirty() -> bool:
    st = subprocess.run(["git", "status", "--porcelain", "--", ".", ":(exclude)data",
                         ":(exclude)runs"], cwd=REPO, capture_output=True, text=True,
                        check=True).stdout
    return bool(st.strip())


def window(now: datetime) -> tuple[datetime, datetime, datetime] | None:
    return next((w for w in WINDOWS if w[0] <= now < w[2]), None)


MIRROR = os.environ.get("LAUNCHER_MIRROR_RUNS")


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
    data = os.environ.get("SENSORLLM_DATA")
    if not data or not (Path(data) / "hapt").exists():
        log(f"ABORT SENSORLLM_DATA unset or has no hapt/ ({data!r})")
        return 5
    (LOGDIR / "idle_launcher.pid").write_text(str(os.getpid()))
    log(f"START pid={os.getpid()} repo={REPO} head={subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()[:12]} mirror={MIRROR} queue={QUEUE} windows(UTC)="
        + ", ".join(f"{a:%m-%d %H:%M}-{c:%H:%M} (launch<{b:%H:%M})" for a, b, c in WINDOWS))
    for model, task in QUEUE:
        while True:
            now = datetime.now(UTC)
            if now >= FINAL:
                log(f"FINAL deadline passed before {model}/{task}; stopping")
                return 0
            w = window(now)
            if w is None or now >= w[1]:
                nxt = next(a for a, _, _ in WINDOWS if a > now)
                log(f"outside launch window; sleeping until {nxt:%Y-%m-%d %H:%M}Z")
                time.sleep(max(60.0, (nxt - now).total_seconds()))
                continue
            if dirty():
                log("tree dirty outside runs/ and data/; waiting 60 s")
                time.sleep(60)
                continue
            g = idle_card()
            if g is None:
                state = " ".join(f"{k}:{m}MiB/{u}%" for k, (m, u) in gpus().items())
                log(f"no fully idle card for {model}/{task} [{state}]; polling in {POLL_S}s")
                time.sleep(POLL_S)
                continue
            before = set((REPO / "runs").iterdir())
            arms, n = ARMS[task]
            cmd = ["uv", "run", "python", "scripts/run.py", "--model-cfg",
                   f"configs/models/{model}.yaml", "--task-cfg", f"configs/tasks/{task}.yaml",
                   "--arms", arms, "--items", str(n), "--run-type", "confirmatory", "--gpu", str(g)]
            runlog = LOGDIR / f"{model}_{task}_gpu{g}_{datetime.now(UTC):%Y%m%dT%H%MZ}.log"
            log(f"LAUNCH {model}/{task} on GPU {g} (default 0.85) log={runlog.name}")
            with open(runlog, "w") as f:
                rc = subprocess.run(cmd, cwd=REPO, stdout=f, stderr=subprocess.STDOUT,
                                    check=False).returncode
            text = runlog.read_text(errors="replace").lower()
            new = sorted(set((REPO / "runs").iterdir()) - before)
            status = None
            if new:
                status = json.loads((new[-1] / "MANIFEST.json").read_text()).get("status")
                mirror(new[-1])
            if any(s in text for s in OOM):
                log(f"ABORT OOM {model}/{task} on GPU {g} rc={rc} dir={new[-1].name if new else None}"
                    "; launcher stopped (no retry) — PI to reassess")
                return 3
            if rc != 0 or status != "complete":
                log(f"ABORT {model}/{task} rc={rc} status={status} "
                    f"dir={new[-1].name if new else None}; launcher stopped (no retry)")
                return 2
            log(f"EXIT {model}/{task} rc=0 dir={new[-1].name} status=complete")
            break
    log("queue complete")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001 — log and stop, never retry
        log(f"ABORT launcher exception {type(e).__name__}: {e}")
        sys.exit(4)
