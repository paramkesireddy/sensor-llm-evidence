"""Experiment runner: writes append-only JSONL + MANIFEST.json under runs/."""

from __future__ import annotations

from pathlib import Path


def run_experiment(model_cfg: Path, task_cfg: Path, arm: str, out_root: Path) -> Path:
    """Run one (model, task, arm) cell; return the new run directory."""
    raise NotImplementedError


def write_manifest(run_dir: Path, model_cfg: Path, task_cfg: Path) -> None:
    """Write MANIFEST.json (git SHA, config hash, pinned HF revision)."""
    raise NotImplementedError
