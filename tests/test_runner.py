"""Runner provenance tests (CPU only, fake engine; no vLLM/GPU).

Data dir from $SENSORLLM_DATA (default ./data); tests needing HAPT skip without it.
"""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import sensorllm.runner as R
from sensorllm.engine import request_latency_s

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
