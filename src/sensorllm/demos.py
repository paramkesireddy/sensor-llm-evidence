"""Demonstration (in-context example) selection, incl. same-user adjacency protocol."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


def select_demos(
    query: Any, pool: Sequence[Any], k: int, strategy: str, seed: int
) -> list[Any]:
    """Select ``k`` demonstrations for ``query`` from ``pool`` using ``strategy``."""
    raise NotImplementedError


def same_user_adjacency_rate(items: Sequence[Any], label: str) -> float:
    """Fraction of demos for items of ``label`` drawn from the same user as the query."""
    raise NotImplementedError
