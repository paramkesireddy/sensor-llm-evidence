"""Non-LLM reference baselines on the same evaluation items."""

from __future__ import annotations

import numpy as np


def majority_baseline(y_train: np.ndarray, n_test: int) -> np.ndarray:
    """Predict the majority training class for every test item."""
    raise NotImplementedError


def feature_baseline(
    X_train: np.ndarray, y_train: np.ndarray, X_test: np.ndarray, seed: int
) -> np.ndarray:
    """Fit a simple feature-based classifier and predict test labels."""
    raise NotImplementedError
