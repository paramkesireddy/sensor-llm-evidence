"""Oracles for the pre-registered statistics (hand-computable values)."""

import numpy as np
import pytest

from sensorllm import stats as S


def test_mcnemar_exact_hand_value():
    # a right/b wrong on 1 item, a wrong/b right on 6, 3 concordant.
    a = np.array([1, 0, 0, 0, 0, 0, 0, 1, 1, 0], bool)
    b = np.array([0, 1, 1, 1, 1, 1, 1, 1, 1, 0], bool)
    stat, p = S.mcnemar(a, b)
    assert stat == 1
    assert p == pytest.approx(2 * (1 + 7) / 2**7)  # 0.125


def test_mcnemar_no_discordant_pairs():
    a = np.array([1, 0, 1], bool)
    assert S.mcnemar(a, a) == (0, 1.0)


def test_holm_hand_value():
    adj = S.holm(np.array([0.01, 0.04, 0.03]))
    assert adj == pytest.approx([0.03, 0.06, 0.06])


def test_holm_caps_at_one():
    assert S.holm(np.array([0.6, 0.9])) == pytest.approx([1.0, 1.0])


def test_accuracy_summary():
    out = S.accuracy_summary(["A", None, "B", "A"], ["A", "A", "A", "A"])
    assert out == {"n": 4, "raw_acc": 0.5, "cond_acc": 2 / 3, "abstain_rate": 0.25,
                   "n_correct": 2, "n_answered": 3}


def test_paired_bootstrap_delta_deterministic_and_degenerate():
    a = np.ones(50, bool)
    b = np.zeros(50, bool)
    assert S.paired_bootstrap_delta(a, b) == (-1.0, -1.0, -1.0)
    rng = np.random.default_rng(1)
    x, y = rng.random(80) < 0.5, rng.random(80) < 0.6
    assert S.paired_bootstrap_delta(x, y) == S.paired_bootstrap_delta(x, y)
    d, lo, hi = S.paired_bootstrap_delta(x, y)
    assert lo <= d <= hi
    assert d == pytest.approx(y.mean() - x.mean())


def test_bootstrap_p_two_sided_bounds():
    dist = np.array([1.0] * 1999 + [-1.0])
    assert S.bootstrap_p_two_sided(dist, null=0.0) == pytest.approx(2 * 2 / 2001)
    assert S.bootstrap_p_two_sided(np.zeros(10) + 5, null=0.0) == pytest.approx(2 / 11)
