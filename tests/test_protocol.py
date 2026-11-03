"""Baseline evaluation-protocol oracle tests (CLAUDE.md rule 3).

Baseline protocol: test = seg[i], GT demo = seg[i+1], contrast demo = seg[0], i from 1;
n_eval = min(100, len - 2). Data dir from $SENSORLLM_DATA (default ./data).
"""

import os
from pathlib import Path

import pytest

from sensorllm.data.hapt import LABEL2ID, load_hapt

# --- ORACLES (pilot; CLAUDE.md rule 3 — do not edit to make tests pass) -----------------
SEGMENT_COUNTS = {
    "WALKING": 127, "STANDING": 120, "LAYING": 120, "WALKING_UPSTAIRS": 183, "LIE_TO_SIT": 60,
}
EVAL_CAP = {  # len - 2
    "WALKING": 125, "STANDING": 118, "LAYING": 118, "WALKING_UPSTAIRS": 181, "LIE_TO_SIT": 58,
}
LIE_TO_SIT_EVAL_CAP = 58
SAME_USER_ADJACENCY_BASIC = (0.75, 0.84)
SAME_USER_ADJ = {
    "WALKING": 0.77, "STANDING": 0.75, "LAYING": 0.75, "WALKING_UPSTAIRS": 0.84,
    "LIE_TO_SIT": 0.525,
}
SAME_SESSION_ADJ = {
    "WALKING": 0.53, "STANDING": 0.50, "LAYING": 0.50, "WALKING_UPSTAIRS": 0.67,
    "LIE_TO_SIT": 0.034,
}
DISTINCT_EVAL_USERS = {
    "WALKING": 24, "STANDING": 26, "LAYING": 26, "WALKING_UPSTAIRS": 17, "LIE_TO_SIT": 29,
}
ADJ_TOL = 0.015
MAX_EVAL = 100
# -----------------------------------------------------------------------------------------

HAPT_DIR = Path(os.environ.get("SENSORLLM_DATA", "data")) / "hapt"


@pytest.fixture(scope="module")
def hapt():
    if not (HAPT_DIR / "RawData").is_dir():
        pytest.skip(f"HAPT data not found at {HAPT_DIR}; run `make data` or set SENSORLLM_DATA")
    return load_hapt(HAPT_DIR)


def _segs(hapt, label):
    return hapt[LABEL2ID[label]]


def _n_eval(segs):
    return min(MAX_EVAL, len(segs) - 2)


@pytest.mark.parametrize("label,expected", EVAL_CAP.items())
def test_eval_cap(hapt, label, expected):
    assert len(_segs(hapt, label)) - 2 == expected


def test_lie_to_sit_eval_cap(hapt):
    assert _n_eval(_segs(hapt, "LIE_TO_SIT")) == LIE_TO_SIT_EVAL_CAP


@pytest.mark.parametrize("label", EVAL_CAP)
def test_contrast_demo_is_exp01_user01(hapt, label):
    s0 = _segs(hapt, label)[0]
    assert (s0.exp, s0.user) == (1, 1)


@pytest.mark.parametrize("label,expected", SAME_USER_ADJ.items())
def test_same_user_adjacency(hapt, label, expected):
    segs = _segs(hapt, label)
    n = _n_eval(segs)
    rate = sum(segs[i].user == segs[i + 1].user for i in range(1, n + 1)) / n
    assert rate == pytest.approx(expected, abs=ADJ_TOL)


@pytest.mark.parametrize("label,expected", SAME_SESSION_ADJ.items())
def test_same_session_adjacency(hapt, label, expected):
    segs = _segs(hapt, label)
    n = _n_eval(segs)
    rate = sum(segs[i].exp == segs[i + 1].exp for i in range(1, n + 1)) / n
    assert rate == pytest.approx(expected, abs=ADJ_TOL)


@pytest.mark.parametrize("label,expected", DISTINCT_EVAL_USERS.items())
def test_distinct_eval_users(hapt, label, expected):
    segs = _segs(hapt, label)
    n = _n_eval(segs)
    assert len({segs[i].user for i in range(1, n + 1)}) == expected
