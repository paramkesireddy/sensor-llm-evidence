"""Build paper tables strictly from runs/ JSONL with MANIFEST.json."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_runs(runs_root: Path) -> pd.DataFrame:
    """Load all manifested run records; refuse runs lacking a MANIFEST.json."""
    raise NotImplementedError


def main_table(df: pd.DataFrame) -> pd.DataFrame:
    """Per model x arm accuracy table with CIs."""
    raise NotImplementedError
