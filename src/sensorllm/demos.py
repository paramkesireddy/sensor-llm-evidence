"""Demonstration selection for the controlled-slot harness — FROZEN port of the pilot.

All functions return ``{printed_label: Segment}``: the segment shown in the prompt under
``True ANSWER: <printed_label>``. Pass the result to ``sensorllm.prompts.render.render``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

from sensorllm.data.hapt import LABEL2ID, Segment

CANDS3: list[str] = ["LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"]

Data = Mapping[int, Sequence[Segment]]

# The baseline's fixed contrast demos (seg[0] of every class) are exp01/user01.
BASELINE_CONTRAST_USER = 1


def demos_theirs(data: Data, gt: str, i: int, cands: Sequence[str] = CANDS3) -> dict[str, Segment]:
    """Baseline protocol: GT demo = seg[i+1] of gt; contrast demos = seg[0] of each class."""
    return {c: data[LABEL2ID[c]][i + 1] if c == gt else data[LABEL2ID[c]][0] for c in cands}


def demos_heldout_rand(
    data: Data,
    gt: str,
    test_seg: Segment,
    rng: np.random.Generator,
    cands: Sequence[str] = CANDS3,
) -> dict[str, Segment]:
    """One uniformly random demo per class from users other than the test user and user 1.

    User 1 is excluded because the baseline's fixed contrast demos are all exp01/user01,
    so held-out demos never share a user with either the test item or the baseline's
    contrast set. Classes are drawn in ``cands`` order; deterministic given ``rng`` state.
    ``gt`` is accepted for signature symmetry; selection is the same rule for every class.
    """
    excluded = {test_seg.user, BASELINE_CONTRAST_USER}
    out: dict[str, Segment] = {}
    for c in cands:
        pool = [s for s in data[LABEL2ID[c]] if s.user not in excluded]
        if not pool:
            raise ValueError(f"no held-out segments for class {c}")
        out[c] = pool[int(rng.integers(len(pool)))]
    return out


def demos_shuffled(
    data: Data,
    gt: str,
    i: int,
    rng: np.random.Generator,
    cands: Sequence[str] = CANDS3,
) -> tuple[dict[str, Segment], dict[str, str]]:
    """Baseline demos with labels deranged (3 classes): each demo is shown under a wrong label.

    One of the two derangements of 3 is chosen by ``rng.random() < 0.5``:
    ``perm = cands[1:] + cands[:1]`` if true, else ``cands[-1:] + cands[:-1]``.

    Returns ``(demos, label_map)``:
    - ``demos[printed_label]`` is the segment displayed under ``True ANSWER: printed_label``;
    - ``label_map[printed_label]`` is the TRUE class of that displayed segment
      (``label_map[cands[j]] == perm[j]``), never equal to ``printed_label``.
    Segments are the identical objects returned by ``demos_theirs``.
    """
    if len(cands) != 3:
        raise ValueError("demos_shuffled is defined for 3 candidates")
    cands = list(cands)
    theirs = demos_theirs(data, gt, i, cands)
    perm = cands[1:] + cands[:1] if rng.random() < 0.5 else cands[-1:] + cands[:-1]
    label_map = dict(zip(cands, perm, strict=True))
    demos = {printed: theirs[true] for printed, true in label_map.items()}
    return demos, label_map


def donor_seg(
    data: Data, gt: str, test_seg: Segment, cands: Sequence[str] = CANDS3
) -> tuple[str, Segment]:
    """Donor for swap surgery: next class after ``gt`` (cyclic in ``cands``), first segment
    of that class whose user differs from the test user. Returns ``(donor_class, segment)``.
    """
    cands = list(cands)
    donor_cls = cands[(cands.index(gt) + 1) % len(cands)]
    for s in data[LABEL2ID[donor_cls]]:
        if s.user != test_seg.user:
            return donor_cls, s
    raise ValueError(f"no donor segment in {donor_cls} with user != {test_seg.user}")
