"""Experiment runner: append-only JSONL + MANIFEST.json under runs/.

One run directory = one (model, task) pair and a set of arms over a fixed item list.
Items are ``(gt, i)``: test segment ``data[gt][i]`` with the baseline's demo protocol.

Provenance (CLAUDE.md rule 1): MANIFEST.json is written before any generation (git SHA,
config hashes, engine metadata, run_type, ...) and finalized after the last arm
(ended_at, n_jobs, accuracy_by_arm, sha256 of results.jsonl). The runner refuses to start
on a dirty tree (``data/`` and ``runs/`` excepted) and refuses ``confirmatory`` runs unless
tag ``v0-prereg`` exists and is an ancestor of HEAD.

Resume: ``run(..., resume=run_dir)`` reuses that directory, verifies that git SHA and config
hashes match its MANIFEST, and skips every (arm, gt, i) already in results.jsonl.

``latency_s``: arms run as one vLLM batch each, so per-request latency is not observable;
``latency_s`` is the arm's batch wall time divided by its job count (amortized), and
``arm_batch_wall_s`` records the batch wall time itself.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import socket
import subprocess
import time
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import yaml

from sensorllm.data.hapt import LABEL2ID, Segment, load_hapt
from sensorllm.demos import demos_theirs
from sensorllm.parsing import parse
from sensorllm.prompts.render import render
from sensorllm.prompts.surgery import ablate

RUN_TYPES = ("instrument_validation", "confirmatory")
PREREG_TAG = "v0-prereg"
REPO_ROOT = Path(__file__).resolve().parents[2]

Data = Mapping[int, Sequence[Segment]]
Item = tuple[str, int]


@dataclass(frozen=True)
class Job:
    arm: str
    gt: str
    i: int
    user: int
    seed: int
    prompt: str
    meta: dict[str, Any]


ArmFn = Callable[[Data, str, int, Sequence[str], np.random.Generator], tuple[str, dict[str, Any]]]


def _base(data: Data, gt: str, i: int, cands: Sequence[str]) -> str:
    return render(data[LABEL2ID[gt]][i], gt, demos_theirs(data, gt, i, cands), cands=cands)


def _ablated(**flags: bool) -> ArmFn:
    def fn(data, gt, i, cands, rng):  # rng reserved for stochastic arms
        return ablate(_base(data, gt, i, cands), **flags), {}

    return fn


ARMS: dict[str, ArmFn] = {
    "their_full": _ablated(),
    "demos_only": _ablated(role=False, cot=False),
    "seq_stats": _ablated(role=False, demos=False, cot=False),
    "stats_only": _ablated(role=False, demos=False, cot=False, seq=False),
}


def job_seed(arm: str, gt: str, i: int) -> int:
    """Per-job RNG seed: ``zlib.crc32(f"{arm}|{gt}|{i}")``."""
    return zlib.crc32(f"{arm}|{gt}|{i}".encode())


def build_jobs(data: Data, arms: Sequence[str], items: Sequence[Item], cands: Sequence[str]) -> list[Job]:
    jobs = []
    for arm in arms:
        fn = ARMS[arm]
        for gt, i in items:
            seed = job_seed(arm, gt, i)
            prompt, meta = fn(data, gt, i, cands, np.random.default_rng(seed))
            jobs.append(Job(arm, gt, i, data[LABEL2ID[gt]][i].user, seed, prompt, meta))
    return jobs


# ---------------------------------------------------------------- provenance helpers


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], check=False, cwd=REPO_ROOT, capture_output=True, text=True)


def git_state() -> tuple[str, bool]:
    """(HEAD sha, dirty) where dirty ignores data/ and runs/."""
    sha = _git("rev-parse", "HEAD").stdout.strip()
    st = _git("status", "--porcelain", "--", ".", ":(exclude)data", ":(exclude)runs").stdout
    return sha, bool(st.strip())


def check_run_type(run_type: str) -> None:
    if run_type not in RUN_TYPES:
        raise ValueError(f"run_type must be one of {RUN_TYPES}, got {run_type!r}")
    if run_type == "confirmatory":
        if _git("rev-parse", "-q", "--verify", f"refs/tags/{PREREG_TAG}").returncode != 0:
            raise RuntimeError(f"confirmatory run requires tag {PREREG_TAG}; it does not exist")
        if _git("merge-base", "--is-ancestor", PREREG_TAG, "HEAD").returncode != 0:
            raise RuntimeError(f"confirmatory run requires {PREREG_TAG} to be an ancestor of HEAD")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def _write_json(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")
    with tmp.open("rb") as f:
        os.fsync(f.fileno())
    tmp.replace(path)


def read_results(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]


def accuracy_by_arm(records: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in records:
        a = out.setdefault(r["arm"], {"n": 0, "correct": 0, "abstain": 0, "parse_errors": 0})
        a["n"] += 1
        a["correct"] += int(r["correct"])
        a["abstain"] += int(r["abstain"])
        a["parse_errors"] += int(r.get("parse_error") is not None)
    for a in out.values():
        a["accuracy"] = a["correct"] / a["n"]
        a["abstention"] = a["abstain"] / a["n"]
    return out


# ---------------------------------------------------------------- engine protocol


class EngineLike(Protocol):
    def generate(self, prompts: Sequence[str]) -> list[str]: ...
    def engine_meta(self) -> dict[str, Any]: ...


# ---------------------------------------------------------------- main entry


def run(
    model_cfg: Path,
    task_cfg: Path,
    arms: Sequence[str],
    items: Sequence[Item],
    run_type: str,
    tag: str | None = None,
    resume: Path | None = None,
    runs_root: Path = REPO_ROOT / "runs",
    data_root: Path | None = None,
    engine_factory: Callable[..., EngineLike] | None = None,
    gpu_mem_util: float | None = None,
) -> Path:
    """Run every (arm, item) job not already recorded; return the run directory."""
    model_cfg, task_cfg = Path(model_cfg), Path(task_cfg)
    check_run_type(run_type)
    unknown = [a for a in arms if a not in ARMS]
    if unknown:
        raise ValueError(f"unknown arms {unknown}; registry: {sorted(ARMS)}")
    sha, dirty = git_state()
    if dirty:
        raise RuntimeError("git tree is dirty (data/ and runs/ excepted); commit before running")

    task = yaml.safe_load(task_cfg.read_text())
    cands = list(task["classes"])
    cap = int(task["n_per_class"])
    for gt, i in items:
        if gt not in cands or not 1 <= i <= cap:
            raise ValueError(f"item {(gt, i)} outside task {task_cfg.stem} (classes {cands}, i in 1..{cap})")

    cfg_hashes = {"model_cfg": sha256_file(model_cfg), "task_cfg": sha256_file(task_cfg)}
    model_name, task_name = model_cfg.stem, task_cfg.stem

    if resume is not None:
        run_dir = Path(resume)
        manifest = json.loads((run_dir / "MANIFEST.json").read_text())
        for k, v in (("git_sha", sha), ("config_hashes", cfg_hashes), ("run_type", run_type)):
            if manifest[k] != v:
                raise RuntimeError(f"--resume provenance mismatch on {k}: {manifest[k]!r} != {v!r}")
    else:
        stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d_%H%M%S")
        run_dir = Path(runs_root) / f"{stamp}_{model_name}_{task_name}_{tag or run_type}"
        run_dir.mkdir(parents=True, exist_ok=False)
        manifest = None

    results_path = run_dir / "results.jsonl"
    done = {(r["arm"], r["gt"], r["i"]) for r in read_results(results_path)}
    todo_items = {a: [it for it in items if (a, *it) not in done] for a in arms}
    n_todo = sum(len(v) for v in todo_items.values())
    print(f"{run_dir}: {n_todo} jobs to do ({len(done)} already recorded)", flush=True)
    if n_todo == 0:
        return run_dir

    data = load_hapt(Path(data_root or os.environ.get("SENSORLLM_DATA", REPO_ROOT / "data")) / "hapt")

    if engine_factory is None:
        from sensorllm.engine import load_engine as engine_factory  # lazy: vLLM import
    t0 = time.perf_counter()
    engine = engine_factory(model_cfg, gpu_mem_util)
    load_s = time.perf_counter() - t0
    print(f"engine loaded in {load_s:.1f}s", flush=True)

    session = {"started_at": _now(), "load_s": load_s, "n_todo": n_todo, "arms": {}}
    if manifest is None:
        manifest = {
            "run_type": run_type,
            "citable": run_type == "confirmatory",
            "git_sha": sha,
            "git_dirty": dirty,
            "config_hashes": cfg_hashes,
            "model_cfg": str(model_cfg),
            "task_cfg": str(task_cfg),
            "model": model_name,
            "task": task_name,
            "arms": list(arms),
            "items": [list(it) for it in items],
            "engine_meta": engine.engine_meta(),
            "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "hostname": socket.gethostname(),
            "hf_home": os.environ.get("HF_HOME"),
            "started_at": session["started_at"],
            "sessions": [],
        }
    manifest["sessions"].append(session)
    _write_json(run_dir / "MANIFEST.json", manifest)

    for arm in arms:
        its = todo_items[arm]
        if not its:
            continue
        jobs = build_jobs(data, [arm], its, cands)
        t1 = time.perf_counter()
        replies = engine.generate([j.prompt for j in jobs])
        wall = time.perf_counter() - t1
        with results_path.open("a") as f:
            for j, reply in zip(jobs, replies, strict=True):
                pred, err = None, None
                try:
                    pred = parse(reply, cands)
                except Exception as e:  # noqa: BLE001 -- counted, must be 0
                    err = f"{type(e).__name__}: {e}"
                rec = {
                    "model": model_name, "task": task_name, "arm": j.arm, "gt": j.gt, "i": j.i,
                    "user": j.user, "seed": j.seed, "meta": j.meta, "prompt": j.prompt,
                    "prompt_sha256": hashlib.sha256(j.prompt.encode()).hexdigest(),
                    "reply": reply, "pred": pred, "correct": pred == j.gt,
                    "abstain": pred is None, "parse_error": err,
                    "latency_s": wall / len(jobs), "arm_batch_wall_s": wall,
                }
                f.write(json.dumps(rec) + "\n")
            f.flush()
            os.fsync(f.fileno())
        session["arms"][arm] = {"n_jobs": len(jobs), "wall_s": wall}
        print(f"  {arm}: {len(jobs)} jobs in {wall:.1f}s", flush=True)

    records = read_results(results_path)
    session["ended_at"] = _now()
    session["gen_wall_s"] = sum(a["wall_s"] for a in session["arms"].values())
    manifest.update(
        ended_at=session["ended_at"],
        n_jobs=len(records),
        accuracy_by_arm=accuracy_by_arm(records),
        results_sha256=sha256_file(results_path),
    )
    _write_json(run_dir / "MANIFEST.json", manifest)
    return run_dir
