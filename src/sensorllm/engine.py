"""Thin vLLM wrapper: deterministic (greedy) generation from a pinned model config.

Safety (shared machine): ``load_engine`` refuses to start unless ``CUDA_VISIBLE_DEVICES``
names exactly one GPU, and unless ``HF_HOME`` is set (weights must land in the project
cache, not $HOME). ``vllm``/``torch`` are imported lazily so CPU-only tests never touch them.

Chat template: each prompt is wrapped as a single user message with
``tokenizer.apply_chat_template(..., add_generation_prompt=True, tokenize=False)`` and then
tokenized with ``add_special_tokens=False`` (the template already emits BOS; letting vLLM
re-tokenize the text would prepend a second BOS). Token ids go to vLLM directly.

Per-request latency: vLLM 0.33 attaches ``RequestOutput.metrics`` (a ``RequestStateStats``)
only when stats logging is on, so the engine is built with ``disable_log_stats=False``.
There is no ``finished_time`` field, and ``arrival_time`` is a frontend wall-clock stamp
while ``queued_ts``/``last_token_ts`` are engine-core monotonic stamps; subtracting across
the two clocks is meaningless. ``request_latency_s`` therefore reports
``last_token_ts - queued_ts`` (same clock: queue entry -> last generated token), or ``None``
when unavailable.
"""

from __future__ import annotations

import os
import platform
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

GPU_MEMORY_UTILIZATION = 0.85
LATENCY_SOURCE = "vllm RequestStateStats: last_token_ts - queued_ts (engine-core monotonic)"


def request_latency_s(metrics: Any) -> float | None:
    """Queue-entry -> last-token latency from a vLLM ``RequestOutput.metrics``; else None."""
    if metrics is None:
        return None
    q = getattr(metrics, "queued_ts", None)
    last = getattr(metrics, "last_token_ts", None)
    if not isinstance(q, int | float) or not isinstance(last, int | float):
        return None
    if q <= 0 or last <= 0 or last < q:
        return None
    return float(last - q)


@dataclass(frozen=True)
class ModelConfig:
    """Model settings loaded from configs/models/*.yaml."""

    hf_id: str
    revision: str
    dtype: str
    max_new_tokens: int
    temperature: float


def load_model_config(path: str | Path) -> ModelConfig:
    """Load and validate a model YAML config (rejects unpinned revisions)."""
    raw = yaml.safe_load(Path(path).read_text())
    cfg = ModelConfig(
        hf_id=str(raw["hf_id"]),
        revision=str(raw["revision"]),
        dtype=str(raw["dtype"]),
        max_new_tokens=int(raw["max_new_tokens"]),
        temperature=float(raw["temperature"]),
    )
    if cfg.revision == "PIN_ME" or len(cfg.revision) != 40:
        raise ValueError(f"{path}: revision must be a pinned 40-char commit SHA, got {cfg.revision!r}")
    if cfg.temperature != 0.0:
        raise ValueError(f"{path}: only greedy decoding (temperature 0.0) is supported")
    return cfg


def check_single_gpu() -> str:
    """Return CUDA_VISIBLE_DEVICES if it names exactly one GPU; else raise RuntimeError."""
    cvd = os.environ.get("CUDA_VISIBLE_DEVICES")
    if cvd is None or cvd.strip() == "" or "," in cvd:
        raise RuntimeError(
            f"CUDA_VISIBLE_DEVICES must name exactly one explicitly chosen GPU (got {cvd!r})"
        )
    return cvd.strip()


def _load_hf_token(env_path: Path = Path(".env")) -> None:
    """Export HF_TOKEN from .env if not already set. Never prints the value."""
    if os.environ.get("HF_TOKEN") or not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        if line.startswith("HF_TOKEN="):
            tok = line.split("=", 1)[1].strip().strip("'\"")
            if tok:
                os.environ["HF_TOKEN"] = tok
            return


class Engine:
    """Batched greedy text generation backed by vLLM."""

    def __init__(self, config: ModelConfig, gpu_memory_utilization: float | None = None) -> None:
        check_single_gpu()
        if not os.environ.get("HF_HOME"):
            raise RuntimeError("HF_HOME is unset; it must point at the project hf_cache")
        _load_hf_token()
        from vllm import LLM  # lazy: heavy import, needs GPU

        self.config = config
        self.gpu_memory_utilization = gpu_memory_utilization or GPU_MEMORY_UTILIZATION
        self.llm = LLM(
            model=config.hf_id,
            revision=config.revision,
            tokenizer_revision=config.revision,
            dtype=config.dtype,
            gpu_memory_utilization=self.gpu_memory_utilization,
            disable_log_stats=False,  # needed for RequestOutput.metrics (latency)
        )
        self.tokenizer = self.llm.get_tokenizer()

    def chat_token_ids(self, prompt: str) -> list[int]:
        """Token ids for ``prompt`` as one user message plus the generation prompt."""
        text = self.tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True
        )
        return list(self.tokenizer(text, add_special_tokens=False)["input_ids"])

    def generate(self, prompts: Sequence[str]) -> list[str]:
        """Generate one greedy completion per prompt; returned in input order."""
        return [text for text, _ in self.generate_timed(prompts)]

    def generate_timed(self, prompts: Sequence[str]) -> list[tuple[str, float | None]]:
        """Like ``generate`` but pairs each completion with ``request_latency_s`` (or None)."""
        from vllm import SamplingParams
        from vllm.inputs import TokensPrompt

        sp = SamplingParams(temperature=0.0, max_tokens=self.config.max_new_tokens)
        inputs = [TokensPrompt(prompt_token_ids=self.chat_token_ids(p)) for p in prompts]
        outs = self.llm.generate(inputs, sp, use_tqdm=False)
        if len(outs) != len(prompts):
            raise RuntimeError(f"vLLM returned {len(outs)} outputs for {len(prompts)} prompts")
        return [(o.outputs[0].text, request_latency_s(o.metrics)) for o in outs]

    def engine_meta(self) -> dict[str, Any]:
        """Versions and hardware needed to reproduce a run."""
        import torch
        import transformers
        import vllm

        return {
            "vllm": vllm.__version__,
            "torch": torch.__version__,
            "transformers": transformers.__version__,
            "python": platform.python_version(),
            "hf_id": self.config.hf_id,
            "revision": self.config.revision,
            "dtype": self.config.dtype,
            "gpu_memory_utilization": self.gpu_memory_utilization,
            "disable_log_stats": False,
            "latency_source": LATENCY_SOURCE,
            "gpu_name": torch.cuda.get_device_name(0),
            "model_config": asdict(self.config),
        }


def load_engine(model_cfg_path: str | Path, gpu_memory_utilization: float | None = None) -> Engine:
    """Read the model YAML and construct the vLLM engine (one explicit GPU only).

    ``gpu_memory_utilization`` overrides the 0.85 default (instrument-validation knob for
    cohabiting a shared GPU); the value used is recorded in ``engine_meta``.
    """
    check_single_gpu()
    return Engine(load_model_config(model_cfg_path), gpu_memory_utilization)
