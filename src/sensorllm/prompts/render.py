"""Render prompts byte-identically to the IoT-Agent template (upstream commit 1af61d1)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def render_prompt(
    template_name: str,
    query: Mapping[str, Any],
    demos: Sequence[Mapping[str, Any]],
) -> str:
    """Render the full prompt string for one query item with its demonstrations."""
    raise NotImplementedError
