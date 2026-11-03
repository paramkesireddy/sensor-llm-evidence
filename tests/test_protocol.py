"""Demo-selection protocol oracle tests (CLAUDE.md rule 3)."""

import pytest

# --- ORACLES (copied from CLAUDE.md rule 3; do not edit without a prereg amendment) ---
SEGMENT_COUNTS = (127, 120, 120, 183, 60)
LIE_TO_SIT_EVAL_CAP = 58
# Same-user adjacency rate for basic classes must fall within this closed range.
SAME_USER_ADJACENCY_BASIC = (0.75, 0.84)
# ---------------------------------------------------------------------------------------

SKIP = pytest.mark.skip(reason="implement in its build step")


@SKIP
def test_same_user_adjacency_basic_classes_in_range():
    raise NotImplementedError
