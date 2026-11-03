# Pre-registration

**DRAFT — awaiting advisor sign-off; frozen at tag v0-prereg**

## P1

## P2

## P3

## P4

## P5

## P6

## Pilot caveats

- Pilot conflict_stats prompts carried whitespace drift on two gyro stats lines, and the pilot parser could false-positive LAYING on embedded substrings; both fixed here — pilot numbers remain exploratory-only.

## Open controls pending sign-off

- Candidate-order permutation arm for 3-cls (see IDENTIFICATION.md).

## Statistical Plan

- **Design:** paired; every arm is evaluated on the identical set of test items.
- **Pairwise arm accuracy:** McNemar's test on paired per-item correctness.
- **Effect sizes:** accuracy deltas with 95% CIs from a paired bootstrap (2000 resamples).
- **Multiplicity:** Holm correction across the six pre-registered families (P1–P6).
- **Headline metric:** raw accuracy with abstention scored as incorrect, always reported
  alongside conditional accuracy (on non-abstained items) and abstention rate.
