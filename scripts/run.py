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
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--gpu", help="single GPU index; sets CUDA_VISIBLE_DEVICES")
    g.add_argument("--gpus", help="comma-separated GPU indices for tensor parallelism; their count must "
                                  "equal the tensor_parallel_size (config or --tensor-parallel-size)")
    ap.add_argument("--tensor-parallel-size", type=int, default=None,
                    help="override the model config's tensor_parallel_size (recorded in the MANIFEST)")
    ap.add_argument("--tag", default=None, help="run-dir suffix (default: run type)")
    ap.add_argument("--gpu-mem-util", type=float, default=None,
                    help="vLLM gpu_memory_utilization override (default 0.85)")
    ap.add_argument("--resume", type=Path, default=None, help="existing run dir to resume")
    a = ap.parse_args(argv)

    if a.gpu is not None and not a.gpu.isdigit():
        ap.error("--gpu must be exactly one integer GPU index")
    if a.gpus is not None:
        idx = [x.strip() for x in a.gpus.split(",")]
        if len(idx) < 2 or not all(x.isdigit() for x in idx) or len(set(idx)) != len(idx):
            ap.error("--gpus needs >= 2 distinct integer GPU indices")
        if a.tensor_parallel_size is not None and a.tensor_parallel_size != len(idx):
            ap.error("--tensor-parallel-size must equal the number of --gpus")
    if a.gpu_mem_util is not None and not 0.0 < a.gpu_mem_util <= 0.85:
        ap.error("--gpu-mem-util must be in (0, 0.85]")
    os.environ["CUDA_VISIBLE_DEVICES"] = a.gpu if a.gpu is not None else a.gpus  # before torch/vLLM

    import yaml

    from sensorllm.runner import run

    classes = yaml.safe_load(a.task_cfg.read_text())["classes"]
    items = [(gt, i) for gt in classes for i in range(1, a.items + 1)]
    run(a.model_cfg, a.task_cfg, a.arms.split(","), items, a.run_type, tag=a.tag, resume=a.resume,
        gpu_mem_util=a.gpu_mem_util, tensor_parallel_size=a.tensor_parallel_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
