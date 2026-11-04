# Deviations from the baseline's released code

| date | component | ours | baseline's | reason |
|------|-----------|------|------------|--------|
| 2026-11-03 | loader (`sensorllm.data.hapt`) | code-faithful: stride 45 basic / 11 transitions on 50 Hz raw → effective 1.1 Hz basic / 4.5 Hz transitions | paper text: 10 Hz | reproduce what produced their results (released `read_multicls_data_and_preprocess`) |
| 2026-11-03 | scorer (`sensorllm.parsing`) | deterministic word-boundary parser; abstention = incorrect | GPT-3.5-turbo judge (`eval_by_gpt`) | determinism + auditability; calibration: 50-reply hand-label protocol, pending |
| 2026-11-04 | engine (`configs/models/llama8b.yaml`, `sensorllm.engine`) | llama8b engine max_model_len capped 128K->8192 | model default 131072 (vLLM) | memory reservation only; outputs for sequences within the cap are unaffected; required to fit the 0.28 cohabit share. Enforced by a pre-generation assert (max prompt tokens + max_new_tokens < max_model_len, else abort before any generation); the check result is recorded in each run MANIFEST (`context_check`) |
| 2026-11-04 | decoding (`sensorllm.engine`) | greedy (temperature 0.0) | default temperature 0.5 (`common/args.py:86-88`, audit/AUDIT.md claim b) | determinism; pre-registered greedy decoding (prereg/PREREG.md Scope). Logged retroactively: in effect since the engine was built, not previously listed |

| 2026-11-04 | run provenance (`sensorllm.runner`, `sensorllm.engine`; MANIFEST.json) | manifest schema extended (additive) before 32B runs: new `engine_settings` key (vLLM constructor args, resolved prefix caching / max_model_len / gpu_memory_utilization / dtype / engine seed / scheduler limits, SamplingParams incl. seed=None) | n/a (baseline writes no run manifest) | prior runs' engine settings preserved in audit/ENGINE_STARTLINES.md. No change to generation: same LLM kwargs; SamplingParams seed=None equals the vLLM default |
