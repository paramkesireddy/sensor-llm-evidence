"""Pre-registered statistics: McNemar, paired bootstrap, Holm correction."""

from __future__ import annotations

import numpy as np


def mcnemar(correct_a: np.ndarray, correct_b: np.ndarray) -> tuple[float, float]:
    """Exact/asymptotic McNemar test on paired correctness; returns (statistic, p)."""
    raise NotImplementedError


def paired_bootstrap_delta(
    correct_a: np.ndarray,
    correct_b: np.ndarray,
    n_resamples: int = 2000,
    alpha: float = 0.05,
    seed: int = 0,
) -> tuple[float, float, float]:
    """Accuracy delta (b - a) with a paired-bootstrap (1 - alpha) CI: (delta, lo, hi)."""
    raise NotImplementedError


def holm(pvalues: np.ndarray) -> np.ndarray:
    """Holm step-down adjusted p-values."""
    raise NotImplementedError


def accuracy_summary(pred: list[str | None], gold: list[str]) -> dict[str, float]:
    """Raw accuracy (abstain = wrong), conditional accuracy, and abstention rate."""
    raise NotImplementedError
