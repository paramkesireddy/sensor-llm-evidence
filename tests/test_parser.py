"""Parser golden-set tests (cases from the pilot transcript)."""

import pytest

from sensorllm.parsing import parse

CANDS3 = ["LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"]

GOLDEN = [
    ("Analysis...\nSummary: clearly LAYING.", "LAYING"),
    (
        ("...suggest some rotation or leaning, but it's not consistent with the specific "
        "activities provided (LAYING, WALKING_UPSTAIRS, LIE_TO_SIT). Further data or context "
        "might be needed."),
        None,
    ),
    (
        ("QUESTION:\n...following options:\n[LAYING, WALKING_UPSTAIRS, LIE_TO_SIT]\n"
        "Answer: LIE_TO_SIT or SITTING"),
        "LIE_TO_SIT",
    ),
    (
        ("In conclusion, based on the given data, it is not possible to accurately determine "
        "whether the subject is lying, sitting, or walking up stairs. The data suggests ... "
        "dynamic movements and rotations."),
        None,
    ),
    ("the subject transitions: lie-to-sit seems most likely", "LIE_TO_SIT"),
    ("Reasoning: ...\nSummary: The activity is WALKING_UPSTAIRS.", "WALKING_UPSTAIRS"),
    # word-boundary fix: "displaying" must not count as a LAYING mention
    ("The sensor is displaying a stable, repetitive pattern throughout.", None),
]

CANDS2 = ["WALKING", "STANDING"]

GOLDEN_2CLS = [
    ("brief walking upstairs motion, then mostly still. Summary: STANDING", "STANDING"),
]


@pytest.mark.parametrize("text,expected", GOLDEN, ids=list("abcdefg"))
def test_parser_golden(text, expected):
    assert parse(text, CANDS3) == expected


@pytest.mark.parametrize("text,expected", GOLDEN_2CLS, ids=["h"])
def test_parser_golden_2cls(text, expected):
    assert parse(text, CANDS2) == expected
