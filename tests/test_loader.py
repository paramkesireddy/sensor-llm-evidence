"""HAPT loader oracle tests (CLAUDE.md rule 3)."""

import pytest

# --- ORACLES (copied from CLAUDE.md rule 3; do not edit without a prereg amendment) ---
# HAPT loader segment counts, in the order listed in CLAUDE.md rule 3.
SEGMENT_COUNTS = (127, 120, 120, 183, 60)
LIE_TO_SIT_EVAL_CAP = 58
# Same-user adjacency rate for basic classes must fall within this closed range.
SAME_USER_ADJACENCY_BASIC = (0.75, 0.84)
# ---------------------------------------------------------------------------------------

SKIP = pytest.mark.skip(reason="implement in its build step")


@SKIP
def test_segment_counts_match_oracle():
    raise NotImplementedError


@SKIP
def test_lie_to_sit_eval_cap():
    raise NotImplementedError
