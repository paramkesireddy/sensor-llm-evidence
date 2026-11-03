"""Pre-registered statistics: McNemar, paired bootstrap, Holm correction.

Bootstrap conventions (fixed; used by every analysis): resample ITEMS with replacement
(the same index vector for every arm in a paired comparison), ``N_RESAMPLES = 2000``,
``numpy.random.default_rng(SEED)`` with ``SEED = 0`` per statistic, percentile 95% CI
(``nanpercentile`` at 2.5 / 97.5; a resample with an undefined statistic, e.g. conditional
accuracy with zero answered items, is dropped and counted).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from scipy.stats import binom

N_RESAMPLES = 2000
SEED = 0
ALPHA = 0.05


def mcnemar(correct_a: np.ndarray, correct_b: np.ndarray) -> tuple[float, float]:
    """Exact (binomial) two-sided McNemar on paired correctness.

    Returns ``(min(b, c), p)`` where ``b`` = a right & b wrong, ``c`` = a wrong & b right;
    ``p = min(1, 2 * BinomCDF(min(b, c); b + c, 1/2))``; ``(0, 1.0)`` with no discordance.
    """
    a = np.asarray(correct_a, bool)
    b_ = np.asarray(correct_b, bool)
    if a.shape != b_.shape:
        raise ValueError("paired arrays must have equal shape")
    b = int(np.sum(a & ~b_))
    c = int(np.sum(~a & b_))
    if b + c == 0:
        return 0, 1.0
    k = min(b, c)
    return k, float(min(1.0, 2 * binom.cdf(k, b + c, 0.5)))


def bootstrap(
    stat: Callable[[np.ndarray], float],
    n_items: int,
    n_resamples: int = N_RESAMPLES,
    seed: int = SEED,
) -> np.ndarray:
    """Distribution of ``stat(idx)`` over ``n_resamples`` item-index resamples (NaN kept)."""
    rng = np.random.default_rng(seed)
    out = np.empty(n_resamples)
    for r in range(n_resamples):
        out[r] = stat(rng.integers(0, n_items, n_items))
    return out


def percentile_ci(dist: np.ndarray, alpha: float = ALPHA) -> tuple[float, float]:
    lo, hi = np.nanpercentile(dist, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(lo), float(hi)


def bootstrap_p_two_sided(dist: np.ndarray, null: float = 0.0) -> float:
    """Two-sided bootstrap p for H0: statistic == ``null``: ``2 * (min(k_le, k_ge) + 1)/(B + 1)``,
    capped at 1, where ``k_le`` / ``k_ge`` count resamples ``<= null`` / ``>= null``.
    ``p < alpha`` iff (up to the +1 correction) the percentile CI excludes ``null``."""
    d = dist[~np.isnan(dist)]
    k = min(int(np.sum(d <= null)), int(np.sum(d >= null)))
    return float(min(1.0, 2 * (k + 1) / (len(d) + 1)))


def bootstrap_p_equivalence(dist: np.ndarray, margin: float) -> float:
    """Two one-sided bootstrap tests for |statistic| < ``margin``, on the same scale as the
    95% CI rule: ``2 * max(P(<= -margin), P(>= +margin))`` (+1 corrected, capped at 1), so
    ``p < 0.05`` iff the percentile 95% CI lies inside ``(-margin, +margin)``."""
    d = dist[~np.isnan(dist)]
    k = max(int(np.sum(d <= -margin)), int(np.sum(d >= margin)))
    return float(min(1.0, 2 * (k + 1) / (len(d) + 1)))


def paired_bootstrap_delta(
    correct_a: np.ndarray,
    correct_b: np.ndarray,
    n_resamples: int = N_RESAMPLES,
    alpha: float = ALPHA,
    seed: int = SEED,
) -> tuple[float, float, float]:
    """Accuracy delta (b - a) with a paired-bootstrap (1 - alpha) CI: (delta, lo, hi)."""
    a = np.asarray(correct_a, float)
    b = np.asarray(correct_b, float)
    dist = bootstrap(lambda idx: b[idx].mean() - a[idx].mean(), len(a), n_resamples, seed)
    lo, hi = percentile_ci(dist, alpha)
    return float(b.mean() - a.mean()), lo, hi


def holm(pvalues: np.ndarray) -> np.ndarray:
    """Holm step-down adjusted p-values (monotone, capped at 1), in input order."""
    p = np.asarray(pvalues, float)
    m = len(p)
    order = np.argsort(p, kind="stable")
    adj_sorted = np.minimum(1.0, np.maximum.accumulate((m - np.arange(m)) * p[order]))
    out = np.empty(m)
    out[order] = adj_sorted
    return out


def accuracy_summary(pred: Sequence[str | None], gold: Sequence[str]) -> dict[str, float]:
    """Raw accuracy (abstain = wrong), conditional accuracy, and abstention rate."""
    n = len(gold)
    answered = [(p, g) for p, g in zip(pred, gold, strict=True) if p is not None]
    n_correct = sum(p == g for p, g in answered)
    return {
        "n": n,
        "raw_acc": n_correct / n,
        "cond_acc": n_correct / len(answered) if answered else float("nan"),
        "abstain_rate": (n - len(answered)) / n,
        "n_correct": n_correct,
        "n_answered": len(answered),
    }
