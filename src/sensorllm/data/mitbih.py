"""MIT-BIH Arrhythmia Database loader (via wfdb)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class Beat:
    """One annotated heartbeat window."""

    record: str
    sample: int
    symbol: str
    signal: np.ndarray


def load_beats(root: Path, records: list[str] | None = None) -> list[Beat]:
    """Load annotated beats from the MIT-BIH records under ``root``."""
    raise NotImplementedError
