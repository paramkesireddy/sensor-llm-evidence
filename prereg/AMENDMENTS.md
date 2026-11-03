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
