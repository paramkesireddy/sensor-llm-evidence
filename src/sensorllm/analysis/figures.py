"""Build paper figures strictly from runs/ JSONL with MANIFEST.json."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def plot_arm_deltas(df: pd.DataFrame, out_path: Path) -> None:
    """Plot per-arm accuracy deltas with paired-bootstrap CIs."""
    raise NotImplementedError
