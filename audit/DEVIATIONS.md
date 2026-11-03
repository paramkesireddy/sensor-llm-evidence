# Deviations from the baseline's released code

| date | component | ours | baseline's | reason |
|------|-----------|------|------------|--------|
| 2026-11-03 | loader (`sensorllm.data.hapt`) | code-faithful: stride 45 basic / 11 transitions on 50 Hz raw → effective 1.1 Hz basic / 4.5 Hz transitions | paper text: 10 Hz | reproduce what produced their results (released `read_multicls_data_and_preprocess`) |
| 2026-11-03 | scorer (`sensorllm.parsing`) | deterministic word-boundary parser; abstention = incorrect | GPT-3.5-turbo judge (`eval_by_gpt`) | determinism + auditability; calibration: 50-reply hand-label protocol, pending |
