"""Parse model completions into a predicted label or an abstention."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Parsed:
    """Parsed prediction; ``label`` is None when the model abstained/was unparseable."""

    label: str | None
    abstained: bool
    raw: str


def parse_completion(text: str, classes: Sequence[str]) -> Parsed:
    """Extract the predicted class from a completion."""
    raise NotImplementedError
