"""HAPT loader: faithful re-implementation of IoT-Agent ``read_multicls_data_and_preprocess``.

Reads ``RawData/labels.txt`` rows ``(exp, user, class_id, begin, end)`` in file order and,
for each row, slices the raw 50 Hz accelerometer and gyroscope files as::

    stride = 45 if class_id <= 6 else 45 // 4      # 45 basic, 11 transitions
    acc = np.around(acc_file[begin - 1 : end - 1 : stride], 3)   # same for gyro

No down-sampling or filtering is applied beyond that stride.

Sampling rate: effective rate 1.1 Hz basic / 4.5 Hz transitions; the paper states
10 Hz — we follow the released code. (Logged in audit/DEVIATIONS.md.)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

ID2LABEL: dict[int, str] = {
    1: "WALKING",
    2: "WALKING_UPSTAIRS",
    3: "WALKING_DOWNSTAIRS",
    4: "SITTING",
    5: "STANDING",
    6: "LAYING",
    7: "STAND_TO_SIT",
    8: "SIT_TO_STAND",
    9: "SIT_TO_LIE",
    10: "LIE_TO_SIT",
    11: "STAND_TO_LIE",
    12: "LIE_TO_STAND",
}
LABEL2ID: dict[str, int] = {v: k for k, v in ID2LABEL.items()}

BASE_STRIDE = 45


@dataclass(frozen=True)
class Segment:
    """One labelled activity segment (one labels.txt row)."""

    exp: int
    user: int
    acc: np.ndarray  # (n, 3)
    gyr: np.ndarray  # (n, 3)


def stride_for(class_id: int) -> int:
    """Stride used by the baseline: 45 for basic classes (1-6), 45 // 4 for transitions."""
    return BASE_STRIDE if class_id <= 6 else BASE_STRIDE // 4


def read_labels(raw_dir: Path) -> list[tuple[int, int, int, int, int]]:
    """Parse labels.txt into ``(exp, user, class_id, begin, end)`` tuples, in file order."""
    rows: list[tuple[int, int, int, int, int]] = []
    for line in (raw_dir / "labels.txt").read_text().splitlines():
        if not line.strip():
            continue
        exp, user, cid, begin, end = (int(x) for x in line.split())
        rows.append((exp, user, cid, begin, end))
    return rows


def _signal_path(raw_dir: Path, kind: str, exp: int, user: int) -> Path:
    return raw_dir / f"{kind}_exp{exp:02d}_user{user:02d}.txt"


def load_hapt(root: Path) -> dict[int, list[Segment]]:
    """Load HAPT segments grouped by class_id, preserving labels.txt order within each class.

    ``root`` is the extracted dataset directory (containing ``RawData/``).
    """
    raw_dir = Path(root) / "RawData"
    cache: dict[tuple[str, int, int], np.ndarray] = {}

    def signal(kind: str, exp: int, user: int) -> np.ndarray:
        key = (kind, exp, user)
        if key not in cache:
            cache[key] = np.loadtxt(_signal_path(raw_dir, kind, exp, user))
        return cache[key]

    out: dict[int, list[Segment]] = {cid: [] for cid in ID2LABEL}
    for exp, user, cid, begin, end in read_labels(raw_dir):
        s = stride_for(cid)
        acc = np.around(signal("acc", exp, user)[begin - 1 : end - 1 : s], 3)
        gyr = np.around(signal("gyro", exp, user)[begin - 1 : end - 1 : s], 3)
        out[cid].append(Segment(exp=exp, user=user, acc=acc, gyr=gyr))
    return out


def segment_counts(data: dict[int, list[Segment]]) -> dict[str, int]:
    """Number of segments per activity label name."""
    return {ID2LABEL[cid]: len(segs) for cid, segs in data.items()}
