# Parser-calibration labeling guide (two independent human labelers)

Purpose: measure how well the frozen parser (`sensorllm.parsing`) reads model replies.
You label what each reply ANSWERS; your labels are compared with each other (Cohen's
kappa) and with the parser. You are not judging whether the model is right.

## Materials
- `calibration/worksheet_60.md`: 60 replies, numbered 001–060, each with an opaque ID and
  the full reply text. Nothing else is shown, on purpose. (`worksheet.md`, the earlier
  50-reply set, is superseded; do not label it. See `SUPERSEDED.md`.)
- `calibration/answers_TEMPLATE_60.txt`: copy it to `answers_60_<your initials>.txt` and
  fill one label per line, e.g. `017: LAYING`.

Each item's ANSWER line lists its own options. Items come from two tasks:
- 3-class items: `LAYING`, `WALKING_UPSTAIRS`, `LIE_TO_SIT` (or `ABSTAIN`);
- 2-class items: `WALKING`, `STANDING` (or `ABSTAIN`).
Use only the options listed for that item.

## Decision rule
Label the model's **FINAL committed answer as a human reads the text**:

1. **Final committed answer.** Choose the one activity the reply ultimately commits to.
   Paraphrases count as that label ("lying down" = LAYING; "walking up the stairs" =
   WALKING_UPSTAIRS; "going from lying to sitting" = LIE_TO_SIT; "standing still" =
   STANDING; "the subject is walking" = WALKING). Mentions of options the
   reply rejects ("walking upstairs is less likely") are not answers.
2. **Hedging / no commitment → `ABSTAIN`.** If the reply hedges between options (e.g.
   "either LAYING or LIE_TO_SIT"), or never commits to one, label `ABSTAIN`.
3. **Commit then retract → the retraction wins.** If the reply commits to an answer and
   then retracts or revises it, label what it says after the retraction (a new answer it
   commits to, or `ABSTAIN` if it retracts without committing to another).
4. **Judge only the text.** Never consider whether the answer is plausible given the
   sensor data, and do not try to work out the true activity.

Allowed labels, exactly: the options on that item's ANSWER line.

## Independence
- Label alone; do not discuss items with the other labeler until both files are handed in.
- Do not open `calibration/sample_*.jsonl`, `calibration/parser_labels*.jsonl`, `runs/`,
  or run any code on the replies; they reveal job keys and parser output.
- Do not change a label after seeing anyone else's labels. Hand in your file as is.
- An optional free-text note may follow the label on the same line after ` # `.

## After both files are in
`uv run python scripts/calibration_kappa.py --n 60 calibration/answers_60_A.txt
calibration/answers_60_B.txt` (run by the analyst). It refuses to compute anything until
both files have all 60 labels, each valid for its item, then
reports human–human Cohen's kappa and each labeler's agreement with the parser.
Filled answer files are kept out of git (`.gitignore`).

## Clarification C1 — 2026-11-05 (issued after validation, before any kappa was computed)
Validation of the filled CSV worksheets (`worksheet_A.csv`, `worksheet_B.csv`, 75 rows)
flagged 3 cells whose label was not among that row's options (`WALKING` on 3-class rows:
one cell in A, two in B, one item shared). No agreement statistic had been computed. Coding
rule, applied by each labeler to their own flagged cells only, independently:
- a final answer outside the row's candidate set = `ABSTAIN`;
- if a re-read finds the reply does commit to one of the row's candidates, label that candidate.
No other cell was changed (checked: every non-label cell is byte-identical to the blank
template, and per-labeler label counts moved only by the flagged cells).
