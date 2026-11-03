# Evidence Use & Evaluation Sensitivity in LLM Sensor Reasoning (ACM TRUST 2027)

## Non-negotiable research-integrity rules
1. NEVER fabricate, estimate, or extrapolate an experimental result. Every number
   quoted anywhere must trace to a JSONL in runs/ with a MANIFEST.json
   (git SHA, config hash, pinned HF model revision).
   Run types: every MANIFEST.json carries run_type: 'instrument_validation' or
   'confirmatory'. Confirmatory runs require the v0-prereg tag to exist and be an
   ancestor of HEAD. Instrument-validation runs (engine smoke, parser calibration)
   may precede the tag but can never be cited as results.
2. prereg/ is immutable once tagged v0-prereg. Changes only via prereg/AMENDMENTS.md.
3. No experiment runs before `make test` passes. Tests encode pilot oracles:
   HAPT loader counts (127/120/120/183/60; LIE_TO_SIT eval cap 58), protocol
   adjacency stats (same-user 75-84% basic classes), byte-fidelity of our render
   to the IoT-Agent template at upstream commit 1af61d1, parser golden set.
   Pilot regression oracles in tests/ are engineering checks; corrections to documented transcription artifacts are made in-place with a comment and commit note. prereg/ amendments are reserved for the scientific protocol (P1–P6, stats plan).
4. runs/ is append-only; supersede, never delete or rewrite.
5. Every deviation from the baseline's released code is logged in
   audit/DEVIATIONS.md the moment it is introduced.
6. Negative and ambiguous results are reported exactly like positive ones.
7. Ask before: deleting files, force-pushing, editing configs/ defaults,
   or touching prereg/.

## Working style
- One module at a time; test-first wherever an oracle exists.
- Pin everything: deps via uv.lock; HF revisions in configs/models/*.yaml.
- GPUs are shared: check nvidia-smi, then set CUDA_VISIBLE_DEVICES explicitly.
- Secrets in .env only. HF_HOME points at the project hf_cache.
