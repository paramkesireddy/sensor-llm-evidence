"""Tensor-parallel plumbing (PI scope change 2026-11-06; audit/DEVIATIONS.md): the single-GPU
assert is relaxed ONLY when tensor_parallel_size > 1 and exactly that many explicit, distinct GPU
indices are visible. CPU only."""

from pathlib import Path

import pytest

from sensorllm import engine as E


@pytest.mark.parametrize("cvd,tp,ok", [
    ("2", 1, True), ("2,5", 1, False), ("", 1, False), (None, 1, False),
    ("0,2,4,7", 4, True), ("0,2,4", 4, False), ("0,2,4,4", 4, False), ("0,2,x,7", 4, False),
    ("1,6", 2, True), ("1", 2, False), (" 1 , 6 ", 2, True),
])
def test_check_gpus(monkeypatch, cvd, tp, ok):
    if cvd is None:
        monkeypatch.delenv("CUDA_VISIBLE_DEVICES", raising=False)
    else:
        monkeypatch.setenv("CUDA_VISIBLE_DEVICES", cvd)
    if ok:
        assert len(E.check_gpus(tp)) == tp
    else:
        with pytest.raises(RuntimeError):
            E.check_gpus(tp)


def test_check_single_gpu_unchanged(monkeypatch):
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "0,1")
    with pytest.raises(RuntimeError):
        E.check_single_gpu()


def test_qwen32b_config_tp_and_cap():
    cfg = E.load_model_config(Path("configs/models/qwen32b.yaml"))
    assert cfg.tensor_parallel_size == 4 and cfg.max_model_len == 8192
    assert (cfg.dtype, cfg.temperature, cfg.max_new_tokens) == ("bfloat16", 0.0, 1024)
    assert cfg.revision == "5ede1c97bbab6ce5cda5812749b4c0bdf79b18dd"


def test_other_configs_default_tp1():
    for m in ("mistral7b", "llama8b", "qwen7b", "qwen14b"):
        assert E.load_model_config(Path(f"configs/models/{m}.yaml")).tensor_parallel_size == 1


def test_bad_tp_rejected(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text(Path("configs/models/qwen32b.yaml").read_text().replace(
        "tensor_parallel_size: 4", "tensor_parallel_size: 0"))
    with pytest.raises(ValueError):
        E.load_model_config(p)


def test_parse_gpu_free():
    out = "0, 29892, 81920\n2, 28756, 81920\n"
    assert E.parse_gpu_free(out) == {"0": {"free_mib": 29892, "total_mib": 81920},
                                     "2": {"free_mib": 28756, "total_mib": 81920}}


def test_engine_settings_carry_launch_context():
    from types import SimpleNamespace as ns
    vc = ns(model_config=ns(max_model_len=8192, dtype="bf16", seed=0, revision="r", tokenizer_revision="r",
                            enforce_eager=False),
            cache_config=ns(enable_prefix_caching=True, gpu_memory_utilization=0.3, block_size=16,
                            cache_dtype="auto", prefix_caching_hash_algo="sha256"),
            scheduler_config=ns(max_num_seqs=256, max_num_batched_tokens=8192,
                                enable_chunked_prefill=True, async_scheduling=None),
            parallel_config=ns(tensor_parallel_size=4, pipeline_parallel_size=1))
    launch = {"tensor_parallel_size": 4, "gpus": ["0", "2", "4", "7"], "per_card": {}}
    s = E.engine_settings_from({}, vc, {}, "0.33.0", launch=launch)
    assert s["launch"] == launch and s["resolved"]["tensor_parallel_size"] == 4


def test_run_cli_gpus_validation():
    import importlib.util
    spec = importlib.util.spec_from_file_location("runcli", "scripts/run.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    base = ["--model-cfg", "configs/models/qwen32b.yaml", "--task-cfg", "configs/tasks/har3.yaml",
            "--arms", "their_full", "--items", "1", "--run-type", "instrument_validation"]
    for bad in (["--gpus", "1"], ["--gpus", "1,1"], ["--gpus", "0,2", "--tensor-parallel-size", "4"],
                ["--gpu", "0", "--gpus", "1,2"], ["--gpu", "0,1"]):
        with pytest.raises(SystemExit):
            m.main(base + bad)
