"""Controlled prompt surgery on a rendered IoT-Agent prompt — FROZEN port of the pilot.

All edits are regex/string operations on the rendered prompt, exactly as in the pilot.
No improvements without calibration evidence and an audit/DEVIATIONS.md row.

- ``ablate``: remove prompt components (role, statistical features, demonstrations,
  CoT scaffold, raw sequences). Edits are applied in the fixed order
  demos -> seq -> feats -> role -> cot (the demos regex anchors on the CoT text).
- ``swap_test_stats`` / ``swap_test_seq``: replace the TEST block's summary-statistic
  lines / raw-sequence lines with those of a donor segment; demonstration blocks
  (everything before ``MARKER``) are untouched.

Added for the confirmatory registry (new, not pilot ports; same string-surgery style):

- ``consistent_swap``: both stats and sequence of the test block from one donor.
- ``swap_option_order``: reorder the Objective and final-QUESTION option lists only.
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


def consistent_swap(p: str, donor: Segment) -> str:
    """Replace BOTH the test block's stats and raw-sequence lines with ``donor``'s.

    ``swap_test_stats`` then ``swap_test_seq`` with the same donor: the test block is
    entirely the donor's (a consistent item of the donor class), demos untouched. P2 ceiling
    arm: the target label is the donor's class.
    """
    return swap_test_seq(swap_test_stats(p, donor), donor)


# An option list: "[A, B]" or the 3-cls template's "['A, B, C']" quirk (quote kept as found).
_OPTLIST_RE = re.compile(r"\[('?)([A-Z_]+(?:, [A-Z_]+)+)\1\]")


def _rewrite_one(segment: str, ordered: list[str], where: str) -> str:
    matches = list(_OPTLIST_RE.finditer(segment))
    if len(matches) != 1:
        raise ValueError(f"{where}: expected exactly 1 option list, found {len(matches)}")
    m = matches[0]
    shown = m.group(2).split(", ")
    if sorted(shown) != sorted(ordered):
        raise ValueError(f"{where}: option list {shown} is not a permutation of {ordered}")
    q = m.group(1)
    return segment[: m.start()] + f"[{q}{', '.join(ordered)}{q}]" + segment[m.end() :]


def swap_option_order(p: str, ordered_cands: list[str] | tuple[str, ...]) -> str:
    """Show ``ordered_cands`` in the Objective option list and the final QUESTION option list.

    Exactly two rewrites, each asserted: the option list on the line after ``Objective:``,
    and the option list in the final ``QUESTION:`` span (after ``MARKER``, up to
    ``Reasoning:``/``ANSWER:``). Each keeps its own surrounding bytes, including the 3-cls
    ``['A, B, C']`` quirk. Everything else is byte-identical — in particular example blocks
    are NOT reordered and the option lists inside example QUESTIONs keep the template's
    order. This isolates OPTION position; example order is a separate, logged factor.
    """
    ordered = list(ordered_cands)
    # 1) Objective line.
    k = p.index("Objective:\n") + len("Objective:\n")
    end = p.index("\n", k)
    p = p[:k] + _rewrite_one(p[k:end], ordered, "Objective option line") + p[end:]
    # 2) Final QUESTION span.
    head, tail = _split(p)
    q0 = tail.rindex("QUESTION:")
    stops = [j for j in (tail.find("Reasoning:", q0), tail.find("ANSWER:", q0)) if j != -1]
    if not stops:
        raise ValueError("final QUESTION span has no Reasoning:/ANSWER: terminator")
    q1 = min(stops)
    tail = tail[:q0] + _rewrite_one(tail[q0:q1], ordered, "final QUESTION") + tail[q1:]
    return head + MARKER + tail
