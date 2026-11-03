"""Byte-fidelity of our render vs. the IoT-Agent template at upstream commit 1af61d1.

Data dir from $SENSORLLM_DATA (default ./data).
"""

import hashlib
import os
import re
from pathlib import Path

import pytest

from sensorllm.data.hapt import load_hapt
from sensorllm.prompts.render import VENDOR_DIR, demos_theirs, render, render_reference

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
    a = p_ref.index("EXAMPLE1")
    b = p_ref.index("True ANSWER: LAYING")
    c = p_ref.index("EXAMPLE2")
    assert a < b < c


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
