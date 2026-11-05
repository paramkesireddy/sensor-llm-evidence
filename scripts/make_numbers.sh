#!/usr/bin/env bash
# Full make_results invocation behind paper/numbers.json and paper/DIAGNOSTICS.md.
# Add new run dirs here (one --llm-run per completed confirmatory run) and commit.
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run python scripts/make_results.py \
  --classical-run runs/20261103_211100_classical_har3 \
  --llm-run runs/20261103_211129_mistral7b_har3_confirmatory \
  --llm-run runs/20261103_231950_mistral7b_har2_confirmatory \
  --llm-run runs/20261103_235056_qwen7b_har3_confirmatory \
  --llm-run runs/20261104_001138_qwen7b_har2_confirmatory \
  --llm-run runs/20261104_021841_llama8b_har3_confirmatory \
  --llm-run runs/20261104_024657_llama8b_har2_confirmatory \
  --llm-run runs/20261104_131516_qwen14b_har3_confirmatory \
  --llm-run runs/20261104_141829_qwen14b_har2_confirmatory \
  --calibration --s2 "$@"
