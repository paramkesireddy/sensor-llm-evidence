"""CLI entry point: run arms x items for one (model, task) pair. See sensorllm.runner."""

from __future__ import annotations

import argparse
import os
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model-cfg", type=Path, required=True)
    ap.add_argument("--task-cfg", type=Path, required=True)
    ap.add_argument("--arms", required=True, help="comma-separated arm names")
    ap.add_argument("--items", type=int, required=True, help="first N i-values (1..N) per class")
    ap.add_argument("--run-type", required=True, choices=["instrument_validation", "confirmatory"])
    ap.add_argument("--gpu", required=True, help="single GPU index; sets CUDA_VISIBLE_DEVICES")
    ap.add_argument("--tag", default=None, help="run-dir suffix (default: run type)")
    ap.add_argument("--gpu-mem-util", type=float, default=None,
                    help="vLLM gpu_memory_utilization override (default 0.85)")
    ap.add_argument("--resume", type=Path, default=None, help="existing run dir to resume")
    a = ap.parse_args(argv)

    if not a.gpu.isdigit():
        ap.error("--gpu must be exactly one integer GPU index")
    if a.gpu_mem_util is not None and not 0.0 < a.gpu_mem_util <= 0.85:
        ap.error("--gpu-mem-util must be in (0, 0.85]")
    os.environ["CUDA_VISIBLE_DEVICES"] = a.gpu  # before any torch/vLLM import

    import yaml

    from sensorllm.runner import run

    classes = yaml.safe_load(a.task_cfg.read_text())["classes"]
    items = [(gt, i) for gt in classes for i in range(1, a.items + 1)]
    run(a.model_cfg, a.task_cfg, a.arms.split(","), items, a.run_type, tag=a.tag, resume=a.resume,
        gpu_mem_util=a.gpu_mem_util)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
