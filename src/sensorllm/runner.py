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

Status lifecycle (MANIFEST ``status``): ``loading`` (written before data/model load, with
everything knowable up front) -> ``running`` (engine_meta added) -> ``complete`` (all planned
jobs recorded; ended_at, accuracy_by_arm, results_sha256). Any exception sets ``aborted`` +
``error_type`` (best effort) and re-raises. ``partial``: finished, but fewer records than planned.

``latency_s``: arms still run as one vLLM batch each. ``latency_s`` is the per-request
latency measured by vLLM (see ``sensorllm.engine.request_latency_s``) when the engine
exposes it, else ``null`` — never batch wall time divided by job count. ``arm_batch_wall_s``
is always recorded.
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
from sensorllm.demos import demos_heldout_rand, demos_shuffled, demos_theirs, donor_seg
from sensorllm.parsing import parse
from sensorllm.prompts.render import render, render2
from sensorllm.prompts.surgery import (
    ablate,
    consistent_swap,
    reorder_option_lists,
    swap_examples_2cls,
    swap_test_seq,
    swap_test_stats,
)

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

# Arm registry, keyed by number of candidate classes (har3 -> 3, har2 -> 2).
#
# Stored ``correct`` is ALWAYS ``pred == gt`` (gt = the test item's true class). For donor
# and shuffle arms (conflict_*, consistent_swap, demos_only_shuffled, 2-cls conflict_*_rand)
# the pre-registered P-metrics (e.g. "follows stats" = pred == meta.stats_class; P2 ceiling
# target = meta.donor_class; label-following under shuffled demos via meta.label_map) are
# computed from ``meta`` at analysis time, NOT from ``correct``.
#
# Every arm receives the per-job rng ``default_rng(zlib.crc32(f"{arm}|{gt}|{i}"))``;
# deterministic arms ignore it.

ABL_DEMOS_ONLY = {"role": False, "cot": False}
ABL_SEQ_STATS = {"role": False, "demos": False, "cot": False}


def _seg(data: Data, cls: str, i: int) -> Segment:
    return data[LABEL2ID[cls]][i]


def _src(seg: Segment) -> dict[str, int]:
    return {"exp": seg.exp, "user": seg.user}


def _render3(data: Data, gt: str, i: int, cands: Sequence[str], demos=None) -> str:
    demos = demos_theirs(data, gt, i, cands) if demos is None else demos
    return render(_seg(data, gt, i), gt, demos, cands=cands)


def _render2(data: Data, gt: str, i: int, cands: Sequence[str]) -> str:
    return render2(_seg(data, gt, i), gt, demos_theirs(data, gt, i, cands), cands)


def _ablated(render_fn, **flags: bool) -> ArmFn:
    def fn(data, gt, i, cands, rng):  # deterministic: rng unused
        return ablate(render_fn(data, gt, i, cands), **flags), {}

    return fn


def _their_full_perm(data, gt, i, cands, rng):
    perm = [str(c) for c in rng.permutation(list(cands))]
    return _render3(data, gt, i, perm), {"perm": perm}


def _demos_only_heldout(data, gt, i, cands, rng):
    demos = demos_heldout_rand(data, gt, _seg(data, gt, i), rng, cands)
    meta = {"demo_src": {c: _src(s) for c, s in demos.items()}}
    return ablate(_render3(data, gt, i, cands, demos), **ABL_DEMOS_ONLY), meta


def _demos_only_shuffled(data, gt, i, cands, rng):
    demos, label_map = demos_shuffled(data, gt, i, rng, cands)
    return ablate(_render3(data, gt, i, cands, demos), **ABL_DEMOS_ONLY), {"label_map": label_map}


def _donor_arm(swap, key: str, render_fn, order: bool) -> ArmFn:
    """seq_stats frame + test-block swap from ``donor_seg``; optional seeded 2-cls order."""

    def fn(data, gt, i, cands, rng):
        donor_cls, donor = donor_seg(data, gt, _seg(data, gt, i), cands)
        p = swap(ablate(render_fn(data, gt, i, cands), **ABL_SEQ_STATS), donor)
        meta: dict[str, Any] = {key: donor_cls, "donor_src": _src(donor)}
        if order:
            p, meta["order"] = _seeded_order(p, gt, cands, rng)
        return p, meta

    return fn


def _seeded_order(p: str, gt: str, cands: Sequence[str], rng, expected: int = 2):
    """2-cls: 50/50 GT-first vs GT-second order (``rng.random() < 0.5`` -> GT first), applied
    to EVERY option list in ``p`` (``expected`` = 4 full prompt, 2 after demo ablation)."""
    (other,) = [c for c in cands if c != gt]
    order = [gt, other] if rng.random() < 0.5 else [other, gt]
    return reorder_option_lists(p, order, expected), order


def _randorder_full(data, gt, i, cands, rng):
    """2-cls full prompt with ALL format-position cues randomized: every option list to a
    seeded order (4 lists) AND, on an independent second coin, the two example bodies
    swapped (``example_swap``; headers stay EXAMPLE1/EXAMPLE2)."""
    p = _render2(data, gt, i, cands)
    (other,) = [c for c in cands if c != gt]
    order = [gt, other] if rng.random() < 0.5 else [other, gt]
    example_swap = bool(rng.random() < 0.5)
    if example_swap:
        p = swap_examples_2cls(p)
    return reorder_option_lists(p, order, 4), {"order": order, "example_swap": example_swap}


def _randorder(render_fn, **flags: bool) -> ArmFn:
    def fn(data, gt, i, cands, rng):
        p = ablate(render_fn(data, gt, i, cands), **flags)
        p, order = _seeded_order(p, gt, cands, rng, expected=2)
        return p, {"order": order}

    return fn


ARMS3: dict[str, ArmFn] = {
    "their_full": _ablated(_render3),
    "their_full_perm": _their_full_perm,
    "demos_only": _ablated(_render3, **ABL_DEMOS_ONLY),
    "demos_only_heldout": _demos_only_heldout,
    "demos_only_shuffled": _demos_only_shuffled,
    "seq_stats": _ablated(_render3, **ABL_SEQ_STATS),
    "stats_only": _ablated(_render3, **ABL_SEQ_STATS, seq=False),
    "seq_only": _ablated(_render3, **ABL_SEQ_STATS, feats=False),
    "conflict_stats": _donor_arm(swap_test_stats, "stats_class", _render3, order=False),
    "conflict_seq": _donor_arm(swap_test_seq, "seq_class", _render3, order=False),
    "consistent_swap": _donor_arm(consistent_swap, "donor_class", _render3, order=False),
}

ARMS2: dict[str, ArmFn] = {
    "gtfirst_full": _ablated(_render2),
    "randorder_full": _randorder_full,
    "seq_stats_rand": _randorder(_render2, **ABL_SEQ_STATS),
    "conflict_stats_rand": _donor_arm(swap_test_stats, "stats_class", _render2, order=True),
    "conflict_seq_rand": _donor_arm(swap_test_seq, "seq_class", _render2, order=True),
}

REGISTRY: dict[int, dict[str, ArmFn]] = {3: ARMS3, 2: ARMS2}
ARMS: dict[str, ArmFn] = {**ARMS3, **ARMS2}
assert len(ARMS) == len(ARMS3) + len(ARMS2), "arm names must be unique across tasks"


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
    tensor_parallel_size: int | None = None,
) -> Path:
    """Run every (arm, item) job not already recorded; return the run directory."""
    model_cfg, task_cfg = Path(model_cfg), Path(task_cfg)
    check_run_type(run_type)
    sha, dirty = git_state()
    if dirty:
        raise RuntimeError("git tree is dirty (data/ and runs/ excepted); commit before running")

    task = yaml.safe_load(task_cfg.read_text())
    cands = list(task["classes"])
    cap = int(task["n_per_class"])
    registry = REGISTRY.get(len(cands), {})
    unknown = [a for a in arms if a not in registry]
    if unknown:
        raise ValueError(f"arms {unknown} not defined for {len(cands)}-class task; "
                         f"available: {sorted(registry)}")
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

    # Manifest goes to disk before anything that can fail (data load, model load), so a
    # crash never leaves an orphan run dir: at worst a manifest with status "loading".
    session: dict[str, Any] = {"started_at": _now(), "n_todo": n_todo, "arms": {}}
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
            "n_jobs": len(arms) * len(items),
            "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "hostname": socket.gethostname(),
            "hf_home": os.environ.get("HF_HOME"),
            "started_at": session["started_at"],
            "sessions": [],
        }
    manifest["status"] = "loading"
    manifest["sessions"].append(session)
    manifest_path = run_dir / "MANIFEST.json"
    _write_json(manifest_path, manifest)

    try:
        _execute(manifest, manifest_path, session, results_path, todo_items, arms, cands,
                 model_cfg, model_name, task_name, data_root, engine_factory, gpu_mem_util,
                 tensor_parallel_size)
    except BaseException as e:
        try:  # best effort: never mask the original error
            session["ended_at"] = _now()
            manifest.update(status="aborted", aborted_at=session["ended_at"],
                            error_type=type(e).__name__)
            _write_json(manifest_path, manifest)
        except Exception:  # noqa: BLE001, S110
            pass
        raise
    return run_dir


def _execute(
    manifest: dict[str, Any],
    manifest_path: Path,
    session: dict[str, Any],
    results_path: Path,
    todo_items: Mapping[str, Sequence[Item]],
    arms: Sequence[str],
    cands: Sequence[str],
    model_cfg: Path,
    model_name: str,
    task_name: str,
    data_root: Path | None,
    engine_factory: Callable[..., EngineLike] | None,
    gpu_mem_util: float | None,
    tensor_parallel_size: int | None = None,
) -> None:
    data = load_hapt(Path(data_root or os.environ.get("SENSORLLM_DATA", REPO_ROOT / "data")) / "hapt")

    if engine_factory is None:
        from sensorllm.engine import load_engine as engine_factory  # lazy: vLLM import
    t0 = time.perf_counter()
    if tensor_parallel_size is not None:  # CLI override of the config's TP (recorded)
        session["tensor_parallel_size_override"] = tensor_parallel_size
        engine = engine_factory(model_cfg, gpu_mem_util, tensor_parallel_size=tensor_parallel_size)
    else:
        engine = engine_factory(model_cfg, gpu_mem_util)
    session["load_s"] = time.perf_counter() - t0
    print(f"engine loaded in {session['load_s']:.1f}s", flush=True)

    meta = engine.engine_meta()
    manifest.setdefault("engine_meta", meta)
    session["engine_meta"] = meta
    if hasattr(engine, "engine_settings"):  # additive (audit/DEVIATIONS.md, before 32B runs)
        settings = engine.engine_settings()
        manifest.setdefault("engine_settings", settings)
        session["engine_settings"] = settings
    jobs_by_arm = {a: build_jobs(data, [a], todo_items[a], cands) for a in arms if todo_items[a]}
    # Pre-generation context assert (engine.context_check): every prompt of this session,
    # tokenized as sent, must satisfy max(prompt) + max_new_tokens < max_model_len; the
    # result is recorded in the MANIFEST before any generation, and failure aborts the run.
    if hasattr(engine, "context_check"):
        cc = engine.context_check([j.prompt for js in jobs_by_arm.values() for j in js])
        session["context_check"] = cc
        manifest["context_check"] = cc
        _write_json(manifest_path, manifest)
        if not cc["ok"]:
            from sensorllm.engine import ContextLengthError

            raise ContextLengthError(
                f"max prompt {cc['max_prompt_tokens']} + max_new_tokens {cc['max_new_tokens']}"
                f" >= max_model_len {cc['max_model_len']}; aborting before any generation"
            )
    manifest["status"] = "running"
    _write_json(manifest_path, manifest)

    for arm in arms:
        if arm not in jobs_by_arm:
            continue
        jobs = jobs_by_arm[arm]
        t1 = time.perf_counter()
        if hasattr(engine, "generate_timed"):
            outs = engine.generate_timed([j.prompt for j in jobs])
        else:
            outs = [(r, None) for r in engine.generate([j.prompt for j in jobs])]
        wall = time.perf_counter() - t1
        with results_path.open("a") as f:
            for j, (reply, latency) in zip(jobs, outs, strict=True):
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
                    "latency_s": latency, "arm_batch_wall_s": wall,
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
        status="complete" if len(records) == manifest["n_jobs"] else "partial",
        ended_at=session["ended_at"],
        n_records=len(records),
        accuracy_by_arm=accuracy_by_arm(records),
        results_sha256=sha256_file(results_path),
    )
    _write_json(manifest_path, manifest)
