"""Prompt-surgery and demo-selection tests (frozen pilot ports).

Data dir from $SENSORLLM_DATA (default ./data).
"""

import os
import re
from pathlib import Path

import numpy as np
import pytest

from sensorllm.data.hapt import load_hapt
from sensorllm.demos import demos_shuffled, demos_theirs, donor_seg
from sensorllm.prompts.render import CANDS2, render, render2
from sensorllm.prompts.surgery import (
    MARKER,
    ablate,
    consistent_swap,
    reorder_option_lists,
    seq_lines,
    stats_lines,
    swap_examples_2cls,
    swap_option_order,
    swap_test_seq,
    swap_test_stats,
)

# --- ORACLES (pilot; CLAUDE.md rule 3): len(prompt) // 4 ----------------------------------
LEN4_FULL = 2602
LEN4_ABLATED = [
    ({"role": False, "cot": False}, 2108),
    ({"role": False, "demos": False, "cot": False}, 801),
    ({"role": False, "demos": False, "cot": False, "seq": False}, 434),
    ({"role": False, "demos": False, "cot": False, "feats": False}, 501),
]
# -----------------------------------------------------------------------------------------

HAPT_DIR = Path(os.environ.get("SENSORLLM_DATA", "data")) / "hapt"
LAYING = 6
STATS_RE = re.compile(r"^[XYZ]-axis-mean=.*$", re.MULTILINE)
SEQ_RE = re.compile(r"^[XYZ]-axis: .*$", re.MULTILINE)


@pytest.fixture(scope="module")
def data():
    if not (HAPT_DIR / "RawData").is_dir():
        pytest.skip(f"HAPT data not found at {HAPT_DIR}; run `make data` or set SENSORLLM_DATA")
    return load_hapt(HAPT_DIR)


@pytest.fixture(scope="module")
def test_seg(data):
    return data[LAYING][1]


@pytest.fixture(scope="module")
def p(data, test_seg):
    return render(test_seg, "LAYING", demos_theirs(data, "LAYING", 1))


def _blocks(prompt):
    head, tail = prompt.split(MARKER)
    return head, tail


def _example1(head):
    return head[head.index("EXAMPLE1:") : head.index("EXAMPLE2:")]


# ---- ablate ------------------------------------------------------------------------------

def test_len_full(p):
    assert len(p) // 4 == LEN4_FULL


@pytest.mark.parametrize("kw,expected", LEN4_ABLATED)
def test_len_ablated(p, kw, expected):
    assert len(ablate(p, **kw)) // 4 == expected


def test_ablate_demos(p):
    q = ablate(p, demos=False)
    assert "EXAMPLE1" not in q
    assert "Here are some useful examples you can learn from" not in q


def test_ablate_seq(p):
    q = ablate(p, seq=False)
    assert "X-axis-mean=" in q
    assert not SEQ_RE.search(q)


def test_ablate_feats(p):
    q = ablate(p, feats=False)
    assert "X-axis-mean=" not in q
    assert SEQ_RE.search(q)


def test_ablate_role(p):
    assert ablate(p, role=False).startswith("Objective:")
    assert not p.startswith("Objective:")


def test_ablate_cot(p):
    assert ablate(p, cot=False).endswith("ANSWER:")


# ---- formatting helpers reproduce the template exactly --------------------------------------

def test_stats_and_seq_lines_match_template(p, test_seg):
    _, tail = _blocks(p)
    assert STATS_RE.findall(tail) == stats_lines(test_seg)
    assert SEQ_RE.findall(tail) == seq_lines(test_seg)


# ---- swap surgery --------------------------------------------------------------------------

@pytest.fixture(scope="module")
def donor(data, test_seg):
    cls, seg = donor_seg(data, "LAYING", test_seg)
    assert cls == "WALKING_UPSTAIRS"
    assert seg.user != test_seg.user
    return seg


def test_swap_test_stats(p, donor):
    q = swap_test_stats(p, donor)
    head_p, tail_p = _blocks(p)
    head_q, tail_q = _blocks(q)
    assert STATS_RE.findall(tail_q) == stats_lines(donor)
    assert STATS_RE.findall(tail_q) != STATS_RE.findall(tail_p)
    assert SEQ_RE.findall(tail_q) == SEQ_RE.findall(tail_p)  # test seq byte-unchanged
    assert head_q == head_p
    assert STATS_RE.findall(_example1(head_q)) == STATS_RE.findall(_example1(head_p))


def test_swap_test_seq(p, donor):
    q = swap_test_seq(p, donor)
    head_p, tail_p = _blocks(p)
    head_q, tail_q = _blocks(q)
    assert SEQ_RE.findall(tail_q) == seq_lines(donor)
    assert SEQ_RE.findall(tail_q) != SEQ_RE.findall(tail_p)
    assert STATS_RE.findall(tail_q) == STATS_RE.findall(tail_p)  # test stats byte-unchanged
    assert head_q == head_p
    assert SEQ_RE.findall(_example1(head_q)) == SEQ_RE.findall(_example1(head_p))


# ---- shuffled demos ------------------------------------------------------------------------

@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_demos_shuffled(data, seed):
    demos, label_map = demos_shuffled(data, "LAYING", 1, np.random.default_rng(seed))
    assert all(printed != true for printed, true in label_map.items())
    assert sorted(label_map.values()) == sorted(label_map)
    _demos2, label_map2 = demos_shuffled(data, "LAYING", 1, np.random.default_rng(seed))
    assert label_map2 == label_map
    theirs = demos_theirs(data, "LAYING", 1)
    for printed, true in label_map.items():
        assert demos[printed] is theirs[true]
    assert {id(s) for s in demos.values()} == {id(s) for s in theirs.values()}


def test_demos_shuffled_hits_both_derangements(data):
    maps = {
        tuple(demos_shuffled(data, "LAYING", 1, np.random.default_rng(s))[1].values())
        for s in range(20)
    }
    assert len(maps) == 2


# ---- consistent swap -----------------------------------------------------------------------

def test_consistent_swap(p, donor):
    q = consistent_swap(p, donor)
    head_p, _ = _blocks(p)
    head_q, tail_q = _blocks(q)
    assert head_q == head_p  # every demo block byte-identical
    assert STATS_RE.findall(tail_q) == stats_lines(donor)
    assert SEQ_RE.findall(tail_q) == seq_lines(donor)


# ---- option-order swap ---------------------------------------------------------------------

PERM3 = ["LIE_TO_SIT", "LAYING", "WALKING_UPSTAIRS"]


def _changed_lines(a, b):
    la, lb = a.split("\n"), b.split("\n")
    assert len(la) == len(lb)
    return [k for k, (x, y) in enumerate(zip(la, lb, strict=True)) if x != y]


def test_swap_option_order_rewrites_exactly_two_lines(p):
    q = swap_option_order(p, PERM3)
    lines_p, lines_q = p.split("\n"), q.split("\n")
    changed = _changed_lines(p, q)
    assert len(changed) == 2
    obj = lines_p.index("Objective:") + 1
    assert changed[0] == obj
    assert lines_q[obj].endswith("['" + ", ".join(PERM3) + "']")  # 3-cls quirk preserved
    assert lines_p[obj].replace("LAYING, WALKING_UPSTAIRS, LIE_TO_SIT", ", ".join(PERM3)) == (
        lines_q[obj]
    )
    assert changed[1] > p[: p.index(MARKER)].count("\n")  # second rewrite is in the test block
    assert lines_q[changed[1]] == "[" + ", ".join(PERM3) + "]"
    # example blocks keep the template's option lists and order
    assert _blocks(q)[0].split("Objective:")[1].split("\n", 2)[2] == (
        _blocks(p)[0].split("Objective:")[1].split("\n", 2)[2]
    )


@pytest.mark.parametrize("kw", [{"role": False, "cot": False}, {"role": False, "demos": False, "cot": False}])
def test_swap_option_order_after_ablation(p, kw):
    a = ablate(p, **kw)
    assert len(_changed_lines(a, swap_option_order(a, PERM3))) == 2


def test_swap_option_order_rejects_non_permutation(p):
    with pytest.raises(ValueError):
        swap_option_order(p, ["LAYING", "WALKING_UPSTAIRS", "SITTING"])


# ---- candidate-order permutation arm -------------------------------------------------------

def _perm_jobs(data):
    from sensorllm.runner import build_jobs

    cands = ["LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"]
    items = [(g, i) for g in cands for i in (1, 2, 3)]
    return build_jobs(data, ["their_full_perm"], items, cands)


def test_perm_arm_follows_recorded_permutation(data):
    jobs = _perm_jobs(data)
    seen = set()
    for j in jobs:
        perm = j.meta["perm"]
        assert sorted(perm) == sorted(["LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"])
        seen.add(tuple(perm))
        opt = ", ".join(perm)
        assert j.prompt.count(f"['{opt}']") == 1  # Objective line, quirk preserved
        assert j.prompt.count(f"[{opt}]") == 4  # 3 example QUESTIONs + final QUESTION
        # examples follow candidate order (the 3-cls invariant), here the permuted order
        pos = [j.prompt.index(f"True ANSWER: {lab}") for lab in perm]
        assert pos == sorted(pos)
        # GT demo is still the baseline's seg[i+1] of gt, whatever its position
        ex = _blocks(j.prompt)[0].split("EXAMPLE")[1 + perm.index(j.gt)]
        gt_demo = data[{"LAYING": 6, "WALKING_UPSTAIRS": 2, "LIE_TO_SIT": 10}[j.gt]][j.i + 1]
        assert STATS_RE.findall(ex) == stats_lines(gt_demo)
    assert len(seen) > 1  # permutation actually varies across items


# ---- 2-cls full-format randomization (randorder_full) ---------------------------------------

WALKING, STANDING = 1, 5
OPT_RE = re.compile(r"\[('?)([A-Z_]+(?:, [A-Z_]+)+)\1\]")


@pytest.fixture(scope="module")
def p2(data):
    return render2(data[WALKING][1], "WALKING", demos_theirs(data, "WALKING", 1, CANDS2), CANDS2)


def _ex_section(prompt):
    return prompt.index("EXAMPLE1:"), prompt.index("\nYou need to comprehensively")


def test_reorder_option_lists_full_2cls(p2):
    q = reorder_option_lists(p2, ["STANDING", "WALKING"], 4)
    assert [m.group(2) for m in OPT_RE.finditer(q)] == ["STANDING, WALKING"] * 4
    changed = _changed_lines(p2, q)
    lines_p = p2.split("\n")
    assert len(changed) == 4
    assert all("[WALKING, STANDING]" in lines_p[k] for k in changed)
    assert p2.replace("[WALKING, STANDING]", "[STANDING, WALKING]") == q  # nothing else moved


def test_reorder_option_lists_ablated_2cls(p2):
    a = ablate(p2, role=False, demos=False, cot=False)
    q = reorder_option_lists(a, ["STANDING", "WALKING"], 2)
    assert len(_changed_lines(a, q)) == 2


@pytest.mark.parametrize("wrong", [3, 2])
def test_reorder_option_lists_asserts_count(p2, wrong):
    with pytest.raises(ValueError, match="expected"):
        reorder_option_lists(p2, ["STANDING", "WALKING"], wrong)


def test_swap_examples_2cls(data, p2):
    q = swap_examples_2cls(p2)
    a, b = _ex_section(p2)
    qa, qb = _ex_section(q)
    assert p2[:a] == q[:qa] and p2[b:] == q[qb:]  # bytes outside the example section identical
    assert qb - qa == b - a  # same length: pure exchange
    ex1 = q[qa : q.index("EXAMPLE2:")]
    ex2 = q[q.index("EXAMPLE2:") : qb]
    assert STATS_RE.findall(ex1) == stats_lines(data[STANDING][0])  # contrast demo now first
    assert STATS_RE.findall(ex2) == stats_lines(data[WALKING][2])
    assert ex1.rstrip().endswith("True ANSWER: STANDING")
    assert ex2.rstrip().endswith("True ANSWER: WALKING")
    # slot scaffolds stay with the position (slot 1 " [", slot 2 "[" before the option list)
    assert "following options: [WALKING, STANDING]\nTrue ANSWER: STANDING" in ex1
    assert "following options:[WALKING, STANDING]\nTrue ANSWER: WALKING" in ex2
    assert swap_examples_2cls(q) == p2  # involution


def test_randorder_full_arm(data):
    from sensorllm.runner import build_jobs

    items = [(g, i) for g in CANDS2 for i in range(1, 21)]
    jobs = build_jobs(data, ["randorder_full", "gtfirst_full"], items, CANDS2)
    rand = [j for j in jobs if j.arm == "randorder_full"]
    base = {(j.gt, j.i): j.prompt for j in jobs if j.arm == "gtfirst_full"}
    orders, swaps = set(), set()
    for j in rand:
        order, sw = j.meta["order"], j.meta["example_swap"]
        orders.add(tuple(order) == (j.gt, *[c for c in CANDS2 if c != j.gt]))
        swaps.add(sw)
        assert [m.group(2) for m in OPT_RE.finditer(j.prompt)] == [", ".join(order)] * 4
        expected = base[(j.gt, j.i)]
        if sw:
            expected = swap_examples_2cls(expected)
        assert reorder_option_lists(expected, order, 4) == j.prompt  # nothing else changed
        (other,) = [c for c in CANDS2 if c != j.gt]
        first = j.prompt[j.prompt.index("EXAMPLE1:") : j.prompt.index("EXAMPLE2:")]
        assert first.rstrip().endswith(f"True ANSWER: {other if sw else j.gt}")
    assert orders == {True, False} and swaps == {True, False}  # both coins vary


def test_gtfirst_full_unchanged(data, p2):
    from sensorllm.runner import build_jobs

    (j,) = build_jobs(data, ["gtfirst_full"], [("WALKING", 1)], CANDS2)
    assert j.prompt == p2
