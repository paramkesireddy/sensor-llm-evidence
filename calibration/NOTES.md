# Calibration notes

- 2026-11-05. CSV worksheets A/B (75 rows = 60 stratified sample + 15-reply abstention
  census) were filled by two labelers. First validation flagged 3 non-candidate cells
  (`WALKING` on 3-class rows): A on item `c2f27f3`; B on `c2f27f3` and `cb3afbe`. Labelers
  corrected their own cells under LABELING_GUIDE.md clarification C1 (issued before any kappa
  was computed). Corrected values: A `c2f27f3` = ABSTAIN; B `c2f27f3` = ABSTAIN,
  B `cb3afbe` = ABSTAIN. Re-validation clean.
- The two labelers independently entered the same non-candidate label (`WALKING`) on the
  same item (`c2f27f3`). We report this as evidence that this reply names a non-candidate
  answer.
- Labelers worked blind to parser output, ground truth, arm and run: the worksheet holds
  only item_id, task, candidate labels and reply text (scripts/export_calibration_csv.py).
- Statistics: scripts/make_results.py `--calibration` (sensorllm.analysis.calibration) →
  paper/numbers.json `calibration.*`, paper/DIAGNOSTICS.md. Labeler disagreements are listed
  there and are not adjudicated.
- 2026-11-05. A4(a) extension: 45 replies (Qwen-7B, Llama-8B, Qwen-14B; 10 first-mention-divergent
  + 5 non-divergent each; quotas 4/3/3 + 2/2/1 by arm group; all quotas filled) drawn by
  scripts/make_calibration_extension.py → ext45_worksheet_A.csv / ext45_worksheet_B.csv (blind,
  identical), key_ext45.jsonl (mapping; labelers must not open). HOLD: no S2 score of any full run
  until both extension files return, validate, and the A4(c) gate is evaluated.
