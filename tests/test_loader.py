"""HAPT loader oracle tests (CLAUDE.md rule 3). Data dir from $SENSORLLM_DATA (default ./data)."""

import os
from pathlib import Path

import numpy as np
import pytest

from sensorllm.data.hapt import ID2LABEL, LABEL2ID, load_hapt

# --- ORACLES (pilot; CLAUDE.md rule 3 — do not edit to make tests pass) -----------------
SEGMENT_COUNTS = {
    "WALKING": 127, "WALKING_UPSTAIRS": 183, "WALKING_DOWNSTAIRS": 186,
    "SITTING": 120, "STANDING": 120, "LAYING": 120,
    "STAND_TO_SIT": 60, "SIT_TO_STAND": 62, "SIT_TO_LIE": 60,
    "LIE_TO_SIT": 60, "STAND_TO_LIE": 58, "LIE_TO_STAND": 58,
}
MEDIAN_SEGMENT_LEN = {
    "WALKING": 22,
    # pilot printed int(np.median())=25; true median 25.5; distributions verified identical — see commit message.
    "STANDING": 25.5,
    "LAYING": 25,
    "WALKING_UPSTAIRS": 15,
    "LIE_TO_SIT": 17,
}
LIE_TO_SIT_EVAL_CAP = 58
SAME_USER_ADJACENCY_BASIC = (0.75, 0.84)
# -----------------------------------------------------------------------------------------

HAPT_DIR = Path(os.environ.get("SENSORLLM_DATA", "data")) / "hapt"


@pytest.fixture(scope="module")
def hapt():
    if not (HAPT_DIR / "RawData").is_dir():
        pytest.skip(f"HAPT data not found at {HAPT_DIR}; run `make data` or set SENSORLLM_DATA")
    return load_hapt(HAPT_DIR)


@pytest.mark.parametrize("label,expected", SEGMENT_COUNTS.items())
def test_segment_counts(hapt, label, expected):
    assert len(hapt[LABEL2ID[label]]) == expected


@pytest.mark.parametrize("label,expected", MEDIAN_SEGMENT_LEN.items())
def test_median_segment_length(hapt, label, expected):
    lens = [len(s.acc) for s in hapt[LABEL2ID[label]]]
    assert np.median(lens) == expected


def test_values_rounded_to_3dp(hapt):
    for segs in hapt.values():
        for s in segs:
            assert np.array_equal(s.acc, np.around(s.acc, 3))
            assert np.array_equal(s.gyr, np.around(s.gyr, 3))


def test_shapes_and_users(hapt):
    assert set(hapt) == set(ID2LABEL)
    for segs in hapt.values():
        for s in segs:
            assert 1 <= s.user <= 30
            assert s.acc.ndim == 2 and s.acc.shape[1] == 3
            assert s.gyr.shape == s.acc.shape
