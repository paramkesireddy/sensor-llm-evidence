# Operationalization notes [op] (moved from the paper's former Appendix C)

Where the frozen pre-registration (`prereg/PREREG.md`, tag `v0-prereg`) left a choice open, the
following operationalizations were fixed before analysis. The paper marks them [op]; the code that
implements them is `src/sensorllm/analysis/tables.py`.

- Items are paired by (g, i). Raw accuracy counts abstention as wrong.
- **P3**: Δ = cond(`demos_only`) − cond(`demos_only_heldout`). CI inside (−5, +5) ⇒ no leakage benefit;
  CI lower bound > 0 ⇒ leakage benefit; else inconclusive. Holm input: TOST-style bootstrap equivalence p.
- **P5**: follows-printed-label over answered items; a "positive" shuffle cost is read as a CI excluding 0.
  Holm input: two-sided bootstrap p of the cost.
- **P7**: label and position excess over answered permuted items. Holm input: two-sided bootstrap p of the
  difference.
- **P1**: reference arm `seq_stats_rand`. The inconsistency-handling criterion must hold in BOTH conflict
  arms (mirroring "BOTH" in the motion-veto clause). Holm input: intersection–union p = max over the two
  arms of the exact one-sided binomial p for H0: P(WALKING | answered) ≤ 0.65. Abstention clause per
  amendment A1: conflict-arm abstention ≥ max(2r, 5 percentage points), r = reference abstention rate.
- **P4** clause 2: best LLM arm over arms whose test block is the item's own data.

## P6 operationalization — fixed 2026-11-06T17:55Z, before any Qwen2.5-32B output exists

Frozen text (prereg/PREREG.md): "the pattern 'LAYING is predicted in <15% of conflict items where LAYING is
one side' persists at 32B; falsified if >=30%. Directional: LIE_TO_SIT-as-posture misreadings decline with
scale."

- **Conflict items where LAYING is one side**: HAR-3cls `conflict_stats` and `conflict_seq`, pooled, items
  whose kept-channel class (gt) or transplanted-channel class (donor) is LAYING. Under the cyclic donor rule
  these are the gt=LAYING items (donor WALKING_UPSTAIRS) and the gt=LIE_TO_SIT items (donor LAYING):
  2 classes x 58 items x 2 arms = 232 items per model.
- **Metric**: P(pred == LAYING) over those items, abstentions counted as "not LAYING" (denominator = items,
  matching "of conflict items"); answered-only rate and a 95% item-bootstrap CI reported alongside.
- **Verdict (on the Qwen2.5-32B point estimate, per the frozen thresholds)**: < 15% -> "pattern persists";
  >= 30% -> "falsified"; otherwise "neither threshold met (inconclusive)". The same rate at 7B and 14B is
  reported descriptively. Registered parser primary; S2 bracket reported alongside (AMENDMENTS A4).
- **Directional clause (descriptive; the frozen wording is ambiguous)**: read as P(pred == LAYING) over
  `their_full` items with gt = LIE_TO_SIT (the transition misread as the posture it starts from), at 7B ->
  14B -> 32B; "declines" = strictly decreasing point estimates. Reported, not a verdict.
- **Disclosure**: fixed after the 7B and 14B conflict-arm data (pooled donor/gt rates, window labelings) had
  been seen, but before this metric had been computed for any model and before any 32B output existed.
