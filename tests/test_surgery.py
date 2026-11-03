"""Prompt-surgery tests: each arm edits only its declared span."""

import pytest

SKIP = pytest.mark.skip(reason="implement in its build step")


@SKIP
def test_surgery_changes_only_declared_span():
    raise NotImplementedError
