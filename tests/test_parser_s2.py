"""Secondary scorer S2 (prereg/AMENDMENTS.md A4(b)) golden tests.

THESE ARE S2'S DESIGN SET, NOT ITS VALIDATION. The cases below are the Mistral-7B
calibration replies (calibration/worksheet_A.csv; both labelers agree) on which the frozen
parser disagrees with the human consensus: the 11 last-mention errors of the 60-reply sample
and the 3 escaped-underscore (pattern C) replies of the abstention census. S2 was designed to
read them as the humans did, so passing here proves nothing about S2's accuracy; A4(a)'s
extension sample (Qwen-7B / Llama-8B / Qwen-14B) is the only validation.

Pattern D (paraphrase only, no label word: "lying down") stays ABSTAIN under BOTH scorers;
that is intended (A4(b) adds no paraphrase matching) and is pinned below.

The frozen parser's output on each case is pinned too, so these tests also document that
``parse`` is unchanged.
"""

from pathlib import Path

import pytest

from sensorllm.analysis.calibration import read_csv
from sensorllm.parsing import parse, parse_s2

C3 = ["LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"]
C2 = ["WALKING", "STANDING"]
ROWS = {r["item_id"]: r for r in read_csv(Path("calibration/worksheet_A.csv"))}

# item_id: (human consensus, frozen parser)
LAST_MENTION = {  # pattern A/B: commits first, a rejected/compared option is mentioned last
    "cc21cb7": ("LAYING", "WALKING_UPSTAIRS"), "c8e3fc7": ("WALKING_UPSTAIRS", "LAYING"),
    "caa87c0": ("STANDING", "WALKING"), "cfe9888": ("STANDING", "WALKING"),
    "cddbf1b": ("LAYING", "LIE_TO_SIT"), "c0678b9": ("LAYING", "LIE_TO_SIT"),
    "cb3760f": ("WALKING", "STANDING"), "c003950": ("WALKING_UPSTAIRS", "LAYING"),
    "c549095": ("WALKING_UPSTAIRS", "LIE_TO_SIT"), "c52bab1": ("STANDING", "WALKING"),
    "c728051": ("LAYING", "LIE_TO_SIT"),
}
ESCAPED = {k: ("WALKING_UPSTAIRS", None) for k in ("c1563da", "c5cfbe7", "c56266b")}  # pattern C
PARAPHRASE = {"c4077f8": "LAYING", "cf5bbd8": "LAYING"}  # pattern D: humans LAYING, no label word


def _cands(item: str) -> list[str]:
    return C3 if ROWS[item]["task"] == "HAR-3cls" else C2


@pytest.mark.parametrize("item", sorted(LAST_MENTION | ESCAPED))
def test_s2_reads_design_cases_as_the_humans_did(item):
    human, frozen = (LAST_MENTION | ESCAPED)[item]
    text = ROWS[item]["reply_text"]
    assert parse(text, _cands(item)) == frozen
    assert parse_s2(text, _cands(item)) == human


@pytest.mark.parametrize("item", sorted(PARAPHRASE))
def test_paraphrase_only_abstains_under_both_scorers(item):
    text = ROWS[item]["reply_text"]
    assert parse(text, _cands(item)) is None
    assert parse_s2(text, _cands(item)) is None


def test_s2_units():
    assert parse_s2("LAYING. Not WALKING_UPSTAIRS.", C3) == "LAYING"
    assert parse("LAYING. Not WALKING_UPSTAIRS.", C3) == "WALKING_UPSTAIRS"
    assert parse_s2(r"It is \*\*WALKING\_UPSTAIRS\*\*", C3) == "WALKING_UPSTAIRS"
    # no scope rule: an ANSWER marker after the commitment does not hide it
    assert parse_s2("STANDING. The reasoning behind this answer: walking is unlikely.", C2) \
        == "STANDING"
    # option echoes are still stripped (list containing all candidates)
    assert parse_s2("Options [WALKING, STANDING]. I think STANDING.", C2) == "STANDING"
    assert parse_s2("lie-to-sit, then laying", C3) == "LIE_TO_SIT"
    assert parse_s2("displaying no motion", C3) is None  # word boundary kept
    assert parse_s2("", C3) is None
