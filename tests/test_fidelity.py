"""Byte-fidelity of our render vs. the IoT-Agent template at upstream commit 1af61d1."""

import pytest

SKIP = pytest.mark.skip(reason="implement in its build step")


@SKIP
def test_render_byte_identical_to_upstream_template():
    raise NotImplementedError
