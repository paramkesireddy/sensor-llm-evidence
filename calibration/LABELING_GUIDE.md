# Parser-calibration labeling guide (two independent human labelers)

Purpose: measure how well the frozen parser (`sensorllm.parsing`) reads model replies.
You label what each reply ANSWERS; your labels are compared with each other (Cohen's
kappa) and with the parser. You are not judging whether the model is right.

## Materials
- `calibration/worksheet.md`: 50 replies, numbered 001–050, each with an opaque ID and the
  full reply text. Nothing else is shown, on purpose.
- `calibration/answers_TEMPLATE.txt`: copy it to `answers_<your initials>.txt` and fill one
  label per line, e.g. `017: LAYING`.

The candidate activities in every item are: `LAYING`, `WALKING_UPSTAIRS`, `LIE_TO_SIT`.

## Decision rule
Label the model's **FINAL committed answer as a human reads the text**:

1. **Final committed answer.** Choose the one activity the reply ultimately commits to.
   Paraphrases count as that label ("lying down" = LAYING; "walking up the stairs" =
   WALKING_UPSTAIRS; "going from lying to sitting" = LIE_TO_SIT). Mentions of options the
   reply rejects ("walking upstairs is less likely") are not answers.
2. **Hedging / no commitment → `ABSTAIN`.** If the reply hedges between options (e.g.
   "either LAYING or LIE_TO_SIT"), or never commits to one, label `ABSTAIN`.
3. **Commit then retract → the retraction wins.** If the reply commits to an answer and
   then retracts or revises it, label what it says after the retraction (a new answer it
   commits to, or `ABSTAIN` if it retracts without committing to another).
4. **Judge only the text.** Never consider whether the answer is plausible given the
   sensor data, and do not try to work out the true activity.

Allowed labels, exactly: `LAYING`, `WALKING_UPSTAIRS`, `LIE_TO_SIT`, `ABSTAIN`.

## Independence
- Label alone; do not discuss items with the other labeler until both files are handed in.
- Do not open `calibration/sample_50.jsonl`, `calibration/parser_labels.jsonl`, `runs/`,
  or run any code on the replies; they reveal job keys and parser output.
- Do not change a label after seeing anyone else's labels. Hand in your file as is.
- An optional free-text note may follow the label on the same line after ` # `.

## After both files are in
`uv run python scripts/calibration_kappa.py answers_A.txt answers_B.txt` (run by the
analyst). It refuses to compute anything until both files have all 50 valid labels, then
reports human–human Cohen's kappa and each labeler's agreement with the parser.
Filled answer files are kept out of git (`.gitignore`).
