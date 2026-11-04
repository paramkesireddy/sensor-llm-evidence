"""Runner provenance tests (CPU only, fake engine; no vLLM/GPU).

Data dir from $SENSORLLM_DATA (default ./data); tests needing HAPT skip without it.
"""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import sensorllm.runner as R
from sensorllm.engine import (
    ContextLengthError,
    context_check,
    engine_settings_from,
    load_model_config,
    request_latency_s,
)

MODEL_CFG = Path("configs/models/mistral7b.yaml")
TASK_CFG = Path("configs/tasks/har3.yaml")
DATA_ROOT = Path(os.environ.get("SENSORLLM_DATA", "data"))
ITEMS = [("LAYING", 1), ("WALKING_UPSTAIRS", 1), ("LIE_TO_SIT", 1)]
PRELOAD_KEYS = {
    "git_sha", "git_dirty", "config_hashes", "cuda_visible_devices", "hostname",
    "run_type", "started_at", "status", "n_jobs",
}
needs_data = pytest.mark.skipif(
    not (DATA_ROOT / "hapt").exists(), reason=f"HAPT data not found at {DATA_ROOT / 'hapt'}"
)


class FakeEngine:
    def generate(self, prompts):
        return ["Summary: LAYING"] * len(prompts)

    def engine_meta(self):
        return {"fake": True}


class FakeSettingsEngine(FakeEngine):
    def engine_settings(self):
        return {"fake_settings": True}


class FakeTimedEngine(FakeEngine):
    def generate_timed(self, prompts):
        return [("Summary: LAYING", 0.5 + k) for k in range(len(prompts))]


@pytest.fixture(autouse=True)
def clean_tree(monkeypatch):
    monkeypatch.setattr(R, "git_state", lambda: ("0" * 40, False))


def _manifest(run_root: Path) -> dict:
    (run_dir,) = run_root.iterdir()
    return json.loads((run_dir / "MANIFEST.json").read_text())


def _run(tmp_path, factory, data_root=DATA_ROOT, arms=("stats_only",)):
    return R.run(MODEL_CFG, TASK_CFG, list(arms), ITEMS, "instrument_validation",
                 runs_root=tmp_path, data_root=data_root, engine_factory=factory)


@needs_data
def test_manifest_written_before_model_load(tmp_path):
    seen = {}

    def factory(_cfg, _mem):
        seen.update(_manifest(tmp_path))
        return FakeEngine()

    run_dir = _run(tmp_path, factory)
    assert PRELOAD_KEYS <= seen.keys()
    assert seen["status"] == "loading"
    assert "engine_meta" not in seen
    assert seen["n_jobs"] == len(ITEMS)
    done = _manifest(tmp_path)
    assert done["status"] == "complete"
    assert done["engine_meta"] == {"fake": True}
    assert done["results_sha256"] == R.sha256_file(run_dir / "results.jsonl")


def test_crash_before_load_leaves_manifest_not_orphan(tmp_path):
    with pytest.raises(OSError):
        _run(tmp_path, lambda *_: pytest.fail("engine must not load"),
             data_root=tmp_path / "missing")
    m = _manifest(tmp_path)
    assert PRELOAD_KEYS <= m.keys()
    assert m["status"] == "aborted"
    assert m["error_type"] in {"FileNotFoundError", "OSError"}


@needs_data
def test_crash_during_load_marks_aborted(tmp_path):
    def factory(_cfg, _mem):
        raise RuntimeError("simulated OOM")

    with pytest.raises(RuntimeError, match="simulated OOM"):
        _run(tmp_path, factory)
    m = _manifest(tmp_path)
    assert m["status"] == "aborted"
    assert m["error_type"] == "RuntimeError"


@needs_data
def test_latency_null_without_per_request_timing(tmp_path):
    run_dir = _run(tmp_path, lambda *_: FakeEngine())
    recs = R.read_results(run_dir / "results.jsonl")
    assert all(r["latency_s"] is None for r in recs)
    assert all(isinstance(r["arm_batch_wall_s"], float) for r in recs)


@needs_data
def test_latency_recorded_when_engine_provides_it(tmp_path):
    run_dir = _run(tmp_path, lambda *_: FakeTimedEngine())
    recs = R.read_results(run_dir / "results.jsonl")
    assert [r["latency_s"] for r in recs] == [0.5, 1.5, 2.5]


@pytest.mark.parametrize(
    ("metrics", "expected"),
    [
        (SimpleNamespace(queued_ts=10.0, last_token_ts=12.5), 2.5),
        (None, None),
        (SimpleNamespace(queued_ts=0.0, last_token_ts=12.5), None),  # stats never filled
        (SimpleNamespace(queued_ts=10.0, last_token_ts=9.0), None),  # inconsistent
        (SimpleNamespace(arrival_time=1.7e9), None),  # wrong-clock field only
    ],
)
def test_request_latency_s(metrics, expected):
    assert request_latency_s(metrics) == expected


# --- pre-generation context-length assert (engine.context_check) ---------------------------



class FakeContextEngine(FakeTimedEngine):
    def __init__(self, max_model_len):
        self.limit, self.generated = max_model_len, False

    def context_check(self, prompts):
        return context_check([len(p) for p in prompts], 1024, self.limit)

    def generate_timed(self, prompts):
        self.generated = True
        return super().generate_timed(prompts)


def test_context_check_is_strict():
    assert context_check([7000, 7167], 1024, 8192)["ok"]  # 7167 + 1024 = 8191 < 8192
    out = context_check([7168], 1024, 8192)  # 8192 is not < 8192
    assert not out["ok"]
    assert out["headroom_tokens"] == 0
    assert out["max_prompt_tokens"] == 7168


def test_llama8b_config_caps_context_and_others_do_not():
    assert load_model_config("configs/models/llama8b.yaml").max_model_len == 8192
    assert load_model_config(MODEL_CFG).max_model_len is None


@needs_data
def test_context_overflow_aborts_before_any_generation(tmp_path):
    eng = FakeContextEngine(max_model_len=10)  # every real prompt is longer than 10 chars
    with pytest.raises(ContextLengthError):
        _run(tmp_path, lambda *_: eng)
    m = _manifest(tmp_path)
    assert m["status"] == "aborted"
    assert m["error_type"] == "ContextLengthError"
    assert m["context_check"]["ok"] is False
    assert not eng.generated
    (run_dir,) = tmp_path.iterdir()
    assert not (run_dir / "results.jsonl").exists() or not R.read_results(run_dir / "results.jsonl")


@needs_data
def test_context_check_recorded_in_manifest_when_ok(tmp_path):
    eng = FakeContextEngine(max_model_len=10**9)
    _run(tmp_path, lambda *_: eng)
    m = _manifest(tmp_path)
    assert m["status"] == "complete"
    assert m["context_check"]["ok"] is True
    assert m["context_check"]["n_prompts"] == len(ITEMS)


@needs_data
def test_engine_settings_recorded_when_engine_provides_them(tmp_path):
    _run(tmp_path, lambda *_: FakeSettingsEngine())
    m = _manifest(tmp_path)
    assert m["engine_settings"] == {"fake_settings": True}
    assert m["sessions"][-1]["engine_settings"] == {"fake_settings": True}


@needs_data
def test_engine_settings_absent_for_engines_without_them(tmp_path):
    _run(tmp_path, lambda *_: FakeEngine())
    assert "engine_settings" not in _manifest(tmp_path)


def test_engine_settings_from_resolved_vllm_config():
    ns = SimpleNamespace
    vc = ns(
        model_config=ns(max_model_len=8192, dtype="torch.bfloat16", seed=0, revision="r" * 40,
                        tokenizer_revision="r" * 40, enforce_eager=False),
        cache_config=ns(enable_prefix_caching=True, gpu_memory_utilization=0.5, block_size=16,
                        cache_dtype="auto", prefix_caching_hash_algo="sha256"),
        scheduler_config=ns(max_num_seqs=256, max_num_batched_tokens=8192,
                            enable_chunked_prefill=True, async_scheduling=None),
        parallel_config=ns(tensor_parallel_size=1, pipeline_parallel_size=1),
    )
    ctor = {"model": "m", "gpu_memory_utilization": 0.5}
    s = engine_settings_from(ctor, vc, {"temperature": 0.0, "max_tokens": 1024, "seed": None},
                             "0.33.0")
    assert s["vllm_version"] == "0.33.0"
    assert s["constructor_args"] == ctor
    r = s["resolved"]
    assert r["enable_prefix_caching"] is True and r["max_model_len"] == 8192
    assert r["gpu_memory_utilization"] == 0.5 and r["dtype"] == "torch.bfloat16"
    assert r["model_seed"] == 0 and r["max_num_seqs"] == 256
    assert s["sampling"] == {"temperature": 0.0, "max_tokens": 1024, "seed": None}
    json.dumps(s)  # must be JSON-serialisable


def test_engine_settings_from_fails_loudly_on_missing_field():
    ns = SimpleNamespace
    vc = ns(model_config=ns(), cache_config=ns(), scheduler_config=ns(), parallel_config=ns())
    with pytest.raises(AttributeError):
        engine_settings_from({}, vc, {}, "0.33.0")
