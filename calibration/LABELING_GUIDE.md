# Parser-calibration labeling guide (two independent human labelers)

Purpose: measure how well the parser reads model replies. You label what each reply
ANSWERS; your labels are compared with each other (Cohen's kappa) and with the scorers. You
are not judging whether the model is right.

Workflow updated 2026-11-05 to the CSV worksheets. The decision rules (1–4) are unchanged
from the original guide; rule 5 is clarification C1. The earlier Markdown workflow
(`worksheet_60.md` + `answers_*.txt`) is retired; see the end of this file.

## Materials (one CSV per labeling round; you get the A or the B copy)
| round | file for labeler A | file for labeler B | rows |
|---|---|---|---|
| Mistral-7B calibration (done) | `calibration/worksheet_A.csv` | `calibration/worksheet_B.csv` | 75 |
| A4 extension (current) | `calibration/ext45_worksheet_A.csv` | `calibration/ext45_worksheet_B.csv` | 45 |

Columns: `item_id` (opaque), `task` (HAR-3cls or HAR-2cls), `candidate_labels` (the options
for that row, always including ABSTAIN), `reply_text` (the complete reply), `human_label`
(empty — yours to fill). Nothing else is shown, on purpose. Some replies are empty; label
those by the rules like any other (an empty reply commits to nothing → `ABSTAIN`).

## How to fill it
1. **Work on a separate copy.** Copy your file to `<same name without .csv>_filled.csv`
   (e.g. `ext45_worksheet_A_filled.csv`) and edit only the copy. Never edit or overwrite the
   blank file in `calibration/`.
2. Open it in Excel or Google Sheets (UTF-8 CSV). Fill **only** the `human_label` column,
   one label per row, typed exactly as it appears in that row's `candidate_labels`
   (e.g. `WALKING_UPSTAIRS`, `ABSTAIN`). Do not edit, sort, delete or reorder any other cell
   or row; validation rejects a file whose other cells differ from the blank.
3. Save as CSV (keep the file name) and hand the `_filled.csv` file to the analyst.
4. Every row must have a label. Do not add columns; keep any notes on a separate sheet of
   paper or file, not in the CSV.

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

5. **Answer outside the row's options → `ABSTAIN`** (clarification C1, below). If the
   reply's final answer is not one of that row's `candidate_labels`, label `ABSTAIN`; if a
   re-read finds it does commit to one of the row's candidates, label that candidate.

Allowed labels, exactly: the options in that row's `candidate_labels` cell.

## Independence (no-peeking protocol)
- Label alone; do not discuss items with the other labeler until both files are handed in.
- Do not open `calibration/sample_*.jsonl`, `calibration/key_*.jsonl`,
  `calibration/parser_labels*.jsonl`, `paper/DIAGNOSTICS.md`, `runs/`, or run any code on
  the replies; they reveal job keys, parser or scorer output, or ground truth.
- Do not look at the other labeler's file, or at your own earlier-round labels, while labeling.
- Do not change a label after seeing anyone else's labels, or after seeing any agreement
  statistic. Hand in your file as is.
- If the analyst's validation flags a cell (e.g. a label not among that row's options), you
  correct only your own flagged cells, alone, by the rules above — nothing else.

## After both files are in (analyst)
Validation first (every row labeled; each label among that row's `candidate_labels`; every
other cell byte-identical to the blank). Only then are labels compared:
`scripts/make_numbers.sh` (Mistral round, `sensorllm.analysis.calibration`); the A4 extension
gate is evaluated per model only after both ext45 files return and validate
(prereg/AMENDMENTS.md A4(c)). Filled files are not committed until validation passes.

## Clarification C1 — 2026-11-05 (issued after validation, before any kappa was computed)
Validation of the filled CSV worksheets (`worksheet_A.csv`, `worksheet_B.csv`, 75 rows)
flagged 3 cells whose label was not among that row's options (`WALKING` on 3-class rows:
one cell in A, two in B, one item shared). No agreement statistic had been computed. Coding
rule, applied by each labeler to their own flagged cells only, independently:
- a final answer outside the row's candidate set = `ABSTAIN`;
- if a re-read finds the reply does commit to one of the row's candidates, label that candidate.
No other cell was changed (checked: every non-label cell is byte-identical to the blank
template, and per-labeler label counts moved only by the flagged cells).

## Retired workflow (kept for the record)
The original guide pointed to `worksheet_60.md` (60 replies as Markdown) and
`answers_TEMPLATE_60.txt` (one `NNN: LABEL` line per item), scored by
`scripts/calibration_kappa.py`. No labels were ever recorded in that format; the Mistral
calibration was labeled in `worksheet_A.csv` / `worksheet_B.csv`. The superseded 50-reply set
is described in `SUPERSEDED.md`.
