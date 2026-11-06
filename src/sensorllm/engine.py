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

Context length: a model YAML may cap ``max_model_len`` (a KV-cache memory reservation; e.g.
llama8b 128K -> 8192 to fit a 0.28 cohabit share, audit/DEVIATIONS.md). Before ANY
generation the runner calls ``Engine.context_check`` on every prompt of the run, tokenized
exactly as sent; unless max(prompt_tokens) + max_new_tokens < max_model_len (the engine's
effective value) the run aborts with ``ContextLengthError`` and nothing is generated, so no
reply can ever be truncated by the cap.

Engine settings (MANIFEST ``engine_settings``, additive; added before the Qwen2.5-32B runs,
audit/DEVIATIONS.md): the exact kwargs passed to ``vllm.LLM``, the values vLLM actually
resolved for the settings that can change outputs or batching (prefix caching, KV-cache
block size and dtype, max_model_len, gpu_memory_utilization, dtype, engine seed, scheduler
limits, chunked prefill, async scheduling, parallelism), and the per-request
``SamplingParams`` (greedy; no per-request seed). Read from ``LLM.llm_engine.vllm_config``
(vLLM 0.33.0); a missing field raises instead of being recorded as absent. Runs before this
field have their engine-start config lines preserved in audit/ENGINE_STARTLINES.md.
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
    max_model_len: int | None = None  # optional engine cap; None = model's native length
    tensor_parallel_size: int = 1  # >1 only for models that cannot fit one shared card (qwen32b)


class ContextLengthError(RuntimeError):
    """A prompt plus max_new_tokens would not fit in the engine's max_model_len."""


_RESOLVED = (  # (key in engine_settings.resolved, vllm_config section, attribute)
    ("enable_prefix_caching", "cache_config", "enable_prefix_caching"),
    ("prefix_caching_hash_algo", "cache_config", "prefix_caching_hash_algo"),
    ("block_size", "cache_config", "block_size"),
    ("kv_cache_dtype", "cache_config", "cache_dtype"),
    ("gpu_memory_utilization", "cache_config", "gpu_memory_utilization"),
    ("max_model_len", "model_config", "max_model_len"),
    ("dtype", "model_config", "dtype"),
    ("model_seed", "model_config", "seed"),
    ("revision", "model_config", "revision"),
    ("tokenizer_revision", "model_config", "tokenizer_revision"),
    ("enforce_eager", "model_config", "enforce_eager"),
    ("max_num_seqs", "scheduler_config", "max_num_seqs"),
    ("max_num_batched_tokens", "scheduler_config", "max_num_batched_tokens"),
    ("enable_chunked_prefill", "scheduler_config", "enable_chunked_prefill"),
    ("async_scheduling", "scheduler_config", "async_scheduling"),
    ("tensor_parallel_size", "parallel_config", "tensor_parallel_size"),
    ("pipeline_parallel_size", "parallel_config", "pipeline_parallel_size"),
)


def _jsonable(v: Any) -> Any:
    return v if v is None or isinstance(v, bool | int | float | str) else str(v)


def engine_settings_from(constructor_args: dict[str, Any], vllm_config: Any,
                         sampling: dict[str, Any], vllm_version: str,
                         launch: dict[str, Any] | None = None) -> dict[str, Any]:
    """MANIFEST ``engine_settings``: constructor kwargs + resolved vLLM values + sampling, plus
    the launch context (tensor_parallel_size, GPU set, per-card free memory before load)."""
    resolved = {k: _jsonable(getattr(getattr(vllm_config, sec), attr)) for k, sec, attr in _RESOLVED}
    out = {"vllm_version": vllm_version,
           "constructor_args": {k: _jsonable(v) for k, v in constructor_args.items()},
           "resolved": resolved,
           "sampling": {k: _jsonable(v) for k, v in sampling.items()}}
    if launch is not None:
        out["launch"] = launch
    return out


def context_check(prompt_lens: Sequence[int], max_new_tokens: int, max_model_len: int) -> dict:
    """Pre-generation assert data: ok iff max(prompt_lens) + max_new_tokens < max_model_len."""
    if not prompt_lens:
        raise ValueError("context_check needs at least one prompt")
    longest = max(prompt_lens)
    return {
        "n_prompts": len(prompt_lens),
        "max_prompt_tokens": int(longest),
        "max_new_tokens": int(max_new_tokens),
        "max_model_len": int(max_model_len),
        "headroom_tokens": int(max_model_len - longest - max_new_tokens),
        "ok": longest + max_new_tokens < max_model_len,
    }


def load_model_config(path: str | Path) -> ModelConfig:
    """Load and validate a model YAML config (rejects unpinned revisions)."""
    raw = yaml.safe_load(Path(path).read_text())
    cfg = ModelConfig(
        hf_id=str(raw["hf_id"]),
        revision=str(raw["revision"]),
        dtype=str(raw["dtype"]),
        max_new_tokens=int(raw["max_new_tokens"]),
        temperature=float(raw["temperature"]),
        max_model_len=None if raw.get("max_model_len") is None else int(raw["max_model_len"]),
        tensor_parallel_size=int(raw.get("tensor_parallel_size", 1)),
    )
    if cfg.tensor_parallel_size < 1:
        raise ValueError(f"{path}: tensor_parallel_size must be >= 1")
    if cfg.max_model_len is not None and cfg.max_model_len <= cfg.max_new_tokens:
        raise ValueError(f"{path}: max_model_len must exceed max_new_tokens")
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


def check_gpus(tensor_parallel_size: int) -> list[str]:
    """Validate CUDA_VISIBLE_DEVICES for ``tensor_parallel_size`` and return the GPU indices.

    TP=1: exactly one explicit GPU (``check_single_gpu``, unchanged). TP>1 (PI scope change
    2026-11-06): exactly ``tensor_parallel_size`` explicit, distinct, non-negative integer indices.
    """
    if tensor_parallel_size == 1:
        return [check_single_gpu()]
    cvd = os.environ.get("CUDA_VISIBLE_DEVICES") or ""
    idx = [x.strip() for x in cvd.split(",")]
    if (len(idx) != tensor_parallel_size or not all(x.isdigit() for x in idx)
            or len(set(idx)) != len(idx)):
        raise RuntimeError(f"tensor_parallel_size={tensor_parallel_size} needs exactly that many explicit, "
                           f"distinct GPU indices in CUDA_VISIBLE_DEVICES (got {cvd!r})")
    return idx


def parse_gpu_free(nvidia_smi_csv: str) -> dict[str, dict[str, int]]:
    """Parse ``nvidia-smi --query-gpu=index,memory.free,memory.total --format=csv,noheader,nounits``."""
    out = {}
    for line in nvidia_smi_csv.strip().splitlines():
        i, free, total = (x.strip() for x in line.split(","))
        out[i] = {"free_mib": int(free), "total_mib": int(total)}
    return out


def gpu_free(indices: Sequence[str]) -> dict[str, dict[str, int]]:
    """Per-card free/total memory via nvidia-smi (no CUDA context is created in this process)."""
    import subprocess

    res = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.free,memory.total",
                          "--format=csv,noheader,nounits", "-i", ",".join(indices)],
                         capture_output=True, text=True, check=True)
    return parse_gpu_free(res.stdout)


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

    def __init__(self, config: ModelConfig, gpu_memory_utilization: float | None = None,
                 tensor_parallel_size: int | None = None) -> None:
        tp = tensor_parallel_size or config.tensor_parallel_size
        gpus = check_gpus(tp)
        # measured before vLLM loads anything (nvidia-smi; no CUDA context in this process)
        self.launch = {"tensor_parallel_size": tp, "gpus": gpus, "per_card": gpu_free(gpus)}
        if not os.environ.get("HF_HOME"):
            raise RuntimeError("HF_HOME is unset; it must point at the project hf_cache")
        _load_hf_token()
        from vllm import LLM  # lazy: heavy import, needs GPU

        self.config = config
        self.gpu_memory_utilization = gpu_memory_utilization or GPU_MEMORY_UTILIZATION
        self.constructor_args: dict[str, Any] = dict(
            model=config.hf_id,
            revision=config.revision,
            tokenizer_revision=config.revision,
            dtype=config.dtype,
            gpu_memory_utilization=self.gpu_memory_utilization,
            disable_log_stats=False,  # needed for RequestOutput.metrics (latency)
            **({"max_model_len": config.max_model_len} if config.max_model_len else {}),
            **({"tensor_parallel_size": tp} if tp > 1 else {}),
        )
        self.llm = LLM(**self.constructor_args)
        self.tokenizer = self.llm.get_tokenizer()

    def chat_token_ids(self, prompt: str) -> list[int]:
        """Token ids for ``prompt`` as one user message plus the generation prompt."""
        text = self.tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True
        )
        return list(self.tokenizer(text, add_special_tokens=False)["input_ids"])

    @property
    def max_model_len(self) -> int:
        """The engine's effective context length (vLLM model_config)."""
        return int(self.llm.model_config.max_model_len)

    def context_check(self, prompts: Sequence[str]) -> dict:
        """``context_check`` over ``prompts`` tokenized exactly as ``generate_timed`` sends them."""
        lens = [len(self.chat_token_ids(p)) for p in prompts]
        return context_check(lens, self.config.max_new_tokens, self.max_model_len)

    def generate(self, prompts: Sequence[str]) -> list[str]:
        """Generate one greedy completion per prompt; returned in input order."""
        return [text for text, _ in self.generate_timed(prompts)]

    def generate_timed(self, prompts: Sequence[str]) -> list[tuple[str, float | None]]:
        """Like ``generate`` but pairs each completion with ``request_latency_s`` (or None)."""
        from vllm import SamplingParams
        from vllm.inputs import TokensPrompt

        sp = SamplingParams(**self.sampling_args)
        inputs = [TokensPrompt(prompt_token_ids=self.chat_token_ids(p)) for p in prompts]
        outs = self.llm.generate(inputs, sp, use_tqdm=False)
        if len(outs) != len(prompts):
            raise RuntimeError(f"vLLM returned {len(outs)} outputs for {len(prompts)} prompts")
        return [(o.outputs[0].text, request_latency_s(o.metrics)) for o in outs]

    @property
    def sampling_args(self) -> dict[str, Any]:
        """Per-request SamplingParams kwargs (greedy; seed unset, so no per-request seed)."""
        return {"temperature": 0.0, "max_tokens": self.config.max_new_tokens, "seed": None}

    def engine_settings(self) -> dict[str, Any]:
        """MANIFEST ``engine_settings`` (see module docstring)."""
        import vllm

        return engine_settings_from(self.constructor_args, self.llm.llm_engine.vllm_config,
                                    self.sampling_args, vllm.__version__, launch=self.launch)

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
            "max_model_len": self.max_model_len,
            "disable_log_stats": False,
            "latency_source": LATENCY_SOURCE,
            "gpu_name": torch.cuda.get_device_name(0),
            "model_config": asdict(self.config),
        }


def load_engine(model_cfg_path: str | Path, gpu_memory_utilization: float | None = None,
                tensor_parallel_size: int | None = None) -> Engine:
    """Read the model YAML and construct the vLLM engine (one explicit GPU, or exactly
    tensor_parallel_size explicit GPUs when TP > 1).

    ``gpu_memory_utilization`` overrides the 0.85 default (instrument-validation knob for
    cohabiting a shared GPU); the value used is recorded in ``engine_meta``.
    """
    cfg = load_model_config(model_cfg_path)
    check_gpus(tensor_parallel_size or cfg.tensor_parallel_size)
    return Engine(cfg, gpu_memory_utilization, tensor_parallel_size)
