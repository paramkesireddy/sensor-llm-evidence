"""Controlled prompt surgery: single-factor edits applied to a rendered prompt per arm."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def apply_surgery(prompt: str, arm: str, params: Mapping[str, Any]) -> str:
    """Apply the edit defined by ``arm`` to ``prompt``, changing nothing else."""
    raise NotImplementedError


def diff_spans(original: str, edited: str) -> list[tuple[int, int]]:
    """Return character spans that differ between ``original`` and ``edited``."""
    raise NotImplementedError
