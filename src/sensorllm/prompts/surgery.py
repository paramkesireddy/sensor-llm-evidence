"""Controlled prompt surgery on a rendered IoT-Agent prompt — FROZEN port of the pilot.

All edits are regex/string operations on the rendered prompt, exactly as in the pilot.
No improvements without calibration evidence and an audit/DEVIATIONS.md row.

- ``ablate``: remove prompt components (role, statistical features, demonstrations,
  CoT scaffold, raw sequences). Edits are applied in the fixed order
  demos -> seq -> feats -> role -> cot (the demos regex anchors on the CoT text).
- ``swap_test_stats`` / ``swap_test_seq``: replace the TEST block's summary-statistic
  lines / raw-sequence lines with those of a donor segment; demonstration blocks
  (everything before ``MARKER``) are untouched.
"""

from __future__ import annotations

import re

import numpy as np

from sensorllm.data.hapt import Segment

MARKER = "Now give your response according to the following sensor data:"
AXES = ("X", "Y", "Z")

_DEMOS_RE = re.compile(
    r"\n\nHere are some useful examples you can learn from:\n.*?(?=\nYou need to comprehensively)",
    flags=re.DOTALL,
)
_SEQ_RE = re.compile(r"^[XYZ]-axis: .*\n?", flags=re.MULTILINE)
_FEAT_LINE_RE = re.compile(r"^[XYZ]-axis-mean=.*\n?", flags=re.MULTILINE)
_FEAT_KNOWLEDGE_RE = re.compile(
    r"\nSensor Data and Expert Knowledge:.*?3\. Other domain knowledge:", flags=re.DOTALL
)
_COT_RE = re.compile(
    r"\nYou need to comprehensively analyze.*?"
    r"Summary: Conclude with a brief summary of your findings\.\n",
    flags=re.DOTALL,
)
_STATS_LINE_RE = re.compile(r"^[XYZ]-axis-mean=.*$", flags=re.MULTILINE)
_SEQ_LINE_RE = re.compile(r"^([XYZ]-axis): .*$", flags=re.MULTILINE)


def ablate(
    p: str,
    role: bool = True,
    feats: bool = True,
    demos: bool = True,
    cot: bool = True,
    seq: bool = True,
) -> str:
    """Return ``p`` with every component whose flag is False removed (pilot regexes)."""
    if not demos:
        p = _DEMOS_RE.sub("", p)
    if not seq:
        p = _SEQ_RE.sub("", p)
    if not feats:
        p = _FEAT_LINE_RE.sub("", p)
        p = _FEAT_KNOWLEDGE_RE.sub("\nSensor Data and Expert Knowledge:", p)
    if not role:
        p = p[p.index("Objective:") :]
    if not cot:
        p = _COT_RE.sub("\n", p)
        p = p.replace("Reasoning:\nSummary:", "ANSWER:")
    return p


def stats_lines(seg: Segment) -> list[str]:
    """The six summary-statistic lines exactly as the vendored template formats them.

    Order: acc X, Y, Z then gyro X, Y, Z. Trailing spaces follow the template: every line
    ends with a space except the final gyro Z line (last line of the template's f-string).
    """
    out = []
    for k, ax in enumerate(AXES):
        col = seg.acc[:, k]
        out.append(
            f"{ax}-axis-mean={np.around(col.mean(), 3)}g, {ax}-axis-var={np.around(col.var(), 3)} "
        )
    for k, ax in enumerate(AXES):
        col = seg.gyr[:, k]
        end = "" if ax == "Z" else " "
        out.append(
            f"{ax}-axis-mean={np.around(col.mean(), 3)}rad/s, "
            f"{ax}-axis-var={np.around(col.var(), 3)}{end}"
        )
    return out


def seq_lines(seg: Segment) -> list[str]:
    """The six raw-sequence lines exactly as the template formats them (trailing space)."""
    out = [f"{ax}-axis: " + ", ".join(f"{v} g" for v in seg.acc[:, k]) + " "
           for k, ax in enumerate(AXES)]
    out += [f"{ax}-axis: " + ", ".join(f"{v} rad/s" for v in seg.gyr[:, k]) + " "
            for k, ax in enumerate(AXES)]
    return out


def _split(p: str) -> tuple[str, str]:
    parts = p.split(MARKER)
    if len(parts) != 2:
        raise ValueError(f"expected exactly one MARKER in prompt, found {len(parts) - 1}")
    return parts[0], parts[1]


def _replace_six(tail: str, pattern: re.Pattern[str], lines: list[str]) -> str:
    it = iter(lines)
    new_tail, n = pattern.subn(lambda _m: next(it), tail, count=6)
    if n != 6:
        raise ValueError(f"expected to replace 6 lines in test block, replaced {n}")
    return new_tail


def swap_test_stats(p: str, donor: Segment) -> str:
    """Replace the test block's 6 stats lines with ``donor``'s; demos untouched."""
    head, tail = _split(p)
    return head + MARKER + _replace_six(tail, _STATS_LINE_RE, stats_lines(donor))


def swap_test_seq(p: str, donor: Segment) -> str:
    """Replace the test block's 6 raw-sequence lines with ``donor``'s; demos untouched."""
    head, tail = _split(p)
    return head + MARKER + _replace_six(tail, _SEQ_LINE_RE, seq_lines(donor))
