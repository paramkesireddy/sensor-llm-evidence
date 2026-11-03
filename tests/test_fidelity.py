"""Byte-fidelity of our render vs. the IoT-Agent template at upstream commit 1af61d1.

Data dir from $SENSORLLM_DATA (default ./data).
"""

import hashlib
import os
import re
from pathlib import Path

import pytest

from sensorllm.data.hapt import load_hapt
from sensorllm.prompts.render import (
    CANDS2,
    VENDOR_DIR,
    demos_theirs,
    render,
    render2,
    render_reference,
)
from sensorllm.prompts.surgery import stats_lines

# --- ORACLES (pilot; CLAUDE.md rule 3) -----------------------------------------------------
P_REF_LEN = 10411
OPTIONS_QUIRK = "['LAYING, WALKING_UPSTAIRS, LIE_TO_SIT']"
GT_DEMO_EXP_USER = (2, 1)  # pilot: LAYING[2] = exp02/user01
# -----------------------------------------------------------------------------------------

HAPT_DIR = Path(os.environ.get("SENSORLLM_DATA", "data")) / "hapt"
LAYING = 6


@pytest.fixture(scope="module")
def data():
    if not (HAPT_DIR / "RawData").is_dir():
        pytest.skip(f"HAPT data not found at {HAPT_DIR}; run `make data` or set SENSORLLM_DATA")
    return load_hapt(HAPT_DIR)


@pytest.fixture(scope="module")
def p_ref(data):
    return render_reference(data, "LAYING", 1)


def test_controlled_render_byte_identical(data, p_ref):
    p_ctl = render(data[LAYING][1], "LAYING", demos_theirs(data, "LAYING", 1))
    assert p_ctl == p_ref


def test_pilot_prompt_oracles(p_ref):
    print(f"len(p_ref) = {len(p_ref)}")
    assert len(p_ref) == P_REF_LEN
    assert "frequency of 10Hz" in p_ref
    assert " ".join("0.318") not in p_ref
    assert OPTIONS_QUIRK in p_ref


# example order = candidate order; fixed across items, so label identity is confounded with
# list position in 3-cls — see IDENTIFICATION.md.
ANSWER_SEQUENCE = ["LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"]


def _answer_positions(p):
    return [p.index(f"True ANSWER: {lab}") for lab in ANSWER_SEQUENCE]


def test_examples_in_candidate_order_gt_first(p_ref):
    pos = _answer_positions(p_ref)
    assert pos == sorted(pos)


def test_examples_in_candidate_order_gt_not_first(data):
    p = render_reference(data, "WALKING_UPSTAIRS", 1)
    pos = _answer_positions(p)
    assert pos == sorted(pos)
    # GT demo (WALKING_UPSTAIRS) is EXAMPLE2, not EXAMPLE1, here.
    assert p.index("EXAMPLE1") < pos[0] < p.index("EXAMPLE2") < pos[1]


def test_gt_demo_provenance(data):
    seg = data[LAYING][2]
    assert (seg.exp, seg.user) == GT_DEMO_EXP_USER


def _recorded_hashes() -> dict[str, str]:
    text = (VENDOR_DIR / "README.md").read_text()
    return dict(re.findall(r"^\| (\S+) \| ([0-9a-f]{64}) \|$", text, flags=re.MULTILINE))


@pytest.mark.parametrize("rel", ["imports.py", "common/generate_prompt.py"])
def test_vendored_sha256(rel):
    recorded = _recorded_hashes()
    assert rel in recorded
    actual = hashlib.sha256((VENDOR_DIR / rel).read_bytes()).hexdigest()
    assert actual == recorded[rel]


# ---- 2-cls (template cls_num=2 path) ---------------------------------------------------------

WALKING = 1


@pytest.fixture(scope="module")
def p2(data):
    return render2(data[WALKING][1], "WALKING", demos_theirs(data, "WALKING", 1, CANDS2), CANDS2)


def test_render2_byte_identical_to_reference(data, p2):
    assert p2 == render_reference(data, "WALKING", 1, cands=CANDS2)


def test_render2_gt_first_options(p2):
    # audited GT-first property: every option list is [gt, contract]
    assert p2.count("[WALKING, STANDING]") == 4
    assert "[STANDING, WALKING]" not in p2


def test_render2_example1_is_gt_demo(data, p2):
    ex1 = p2[p2.index("EXAMPLE1:") : p2.index("EXAMPLE2:")]
    stats = re.findall(r"^[XYZ]-axis-mean=.*$", ex1, flags=re.MULTILINE)
    assert stats == stats_lines(data[WALKING][2])
    assert "True ANSWER: WALKING" in ex1
