"""Thin vLLM wrapper: deterministic generation from a pinned model config."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelConfig:
    """Model settings loaded from configs/models/*.yaml."""

    hf_id: str
    revision: str
    dtype: str
    max_new_tokens: int
    temperature: float


def load_model_config(path: str) -> ModelConfig:
    """Load and validate a model YAML config (rejects unpinned revisions)."""
    raise NotImplementedError


class Engine:
    """Batched text generation backed by vLLM."""

    def __init__(self, config: ModelConfig) -> None:
        raise NotImplementedError

    def generate(self, prompts: Sequence[str]) -> list[str]:
        """Generate one completion per prompt."""
        raise NotImplementedError
