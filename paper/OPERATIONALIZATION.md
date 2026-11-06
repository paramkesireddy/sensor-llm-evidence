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
