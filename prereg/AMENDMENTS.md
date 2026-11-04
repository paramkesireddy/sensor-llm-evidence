# Amendments to the pre-registration (prereg/PREREG.md, frozen at tag v0-prereg)

PREREG.md is never edited. Each amendment is appended here, timestamped, with what was
known when it was written.

## A1 — 2026-11-03T23:55Z — P1 inconsistency-handling abstention clause

**Clause amended.** P1: "Inconsistency-handling is supported iff abstention >= 2x the
consistent reference AND answered choices split 45-55%."

**Clarification.** The "2x the consistent reference" abstention clause presumed a positive
reference abstention rate. With reference (seq_stats_rand) abstention rate r, the clause
is read as requiring a genuine abstention spike: conflict-arm abstention
>= max(2r, 5 percentage points).

**Effect.** This only tightens the inconsistency-handling criterion (with r = 0 the
original "2x" would be met by any abstention rate, including 0). The motion-veto
criterion (>= 65% motion-bearing channel in both directions AND abstention within +10 pts
of the reference) is untouched.

**Disclosure of what was visible before this clarification.** Mistral-7B HAR-2cls
(runs/20261103_231950_mistral7b_har2_confirmatory) per-arm aggregates had been computed
and reported: abstention 0 in every arm (including the reference and both conflict arms),
and pooled pred == gt rates per arm (conflict_stats_rand 45.5%, conflict_seq_rand 52.0%).
Per-direction choice splits (per ground-truth class, i.e. which channel carried WALKING)
had not yet been computed.

## A2 — 2026-11-04T02:20Z — descriptive identification rows (documentation only)

**What changes.** prereg/IDENTIFICATION.md gains rows for the registered arms that lacked an
identification entry (their_full; demos_only / demos_only_heldout; demos_only_shuffled;
seq_stats / stats_only / seq_only; conflict_stats / conflict_seq; consistent_swap;
seq_stats_rand; conflict_stats_rand / conflict_seq_rand). The rows are appended under a
heading that names this amendment; the rows frozen at v0-prereg are unchanged.

**What does not change.** No prediction (P1–P7), decision rule, threshold, arm definition,
item set or statistical-plan element is added, removed or altered. Each new row restates what
the arm's frozen code does (sensorllm.runner ARMS, sensorllm.prompts.surgery, sensorllm.demos at
the confirmatory run commits).

**Disclosure of what was visible.** Written after the Mistral-7B HAR-3cls and HAR-2cls and
Qwen2.5-7B HAR-3cls and HAR-2cls confirmatory runs completed and their RESULTS.md files were
generated; Llama-3.1-8B HAR-3cls was running. Because the rows are descriptive and change no
test, the visible results cannot affect any verdict through this amendment.

## A3 — 2026-11-04T16:48Z — P2 reinterpreted as a per-window labeling readout

**Fact recognized.** The consistent_swap arm contains only 2 distinct prompts per donor row
(6 per model). The donor rule (first donor-class segment whose user differs from the test
user) selects the exp1/user1 segment for every test user except user 1, whose items receive
the exp3/user2 segment; the seq_stats frame carries no demonstrations and a fixed option
list, so nothing else in the prompt varies with the item. Donor selection is therefore
near-constant by design (row counts 57+1, 55+3, 53+5 for donor classes LAYING,
WALKING_UPSTAIRS, LIE_TO_SIT). Verified by re-rendering every served prompt
(scripts/verify_rendered_prompts.py; sha256 and meta identical) and tabulated per prompt in
paper/DIAGNOSTICS.md.

**Clause reinterpreted.** P2: "the consistent_swap arm's donor-prediction rate is the
ceiling; all conflict-arm rates are interpreted relative to it." The 58 items of a donor row
are not 58 independent draws, so the row rate is not read as a population ceiling. P2 is
reinterpreted as a per-window labeling readout: for each of the 6 distinct donor windows,
the label each model assigns to that window when both test-block channels come from it.
Conflict-arm rates are read against the relevant window's observed labeling (the conflict
arms use the same donor rule, so the transplanted channel comes from the same windows).
Item-bootstrap CIs are not attached to swap-row rates.

**What does not change.** No prediction (P1, P3-P7), decision rule, threshold, arm
definition, item set or statistical-plan element changes. P2 was interpretive (not a test,
no Holm input), so no verdict is affected.

**Disclosure of what was visible.** Recognized after the consistent_swap data of four models
were visible: Mistral-7B, Qwen2.5-7B, Llama-3.1-8B and Qwen2.5-14B HAR-3cls confirmatory
runs (runs/20261103_211129_mistral7b_har3_confirmatory,
runs/20261103_235056_qwen7b_har3_confirmatory, runs/20261104_021841_llama8b_har3_confirmatory,
runs/20261104_131516_qwen14b_har3_confirmatory), including their per-donor and per-prompt
swap tables. Qwen2.5-32B had not been run.
