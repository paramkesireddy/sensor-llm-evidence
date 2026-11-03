# Pre-registration (frozen at tag v0-prereg)
Approved by advisor 2026-11-03. CMT: ACM TRUST 2027, Symposium 5
(Test and Evaluation, Benchmarking & Assurance), Paper ID 451.

## Scope
Five open-weight models (configs/models/, pinned revisions): family axis
Mistral-7B-v0.3 / Llama-3.1-8B / Qwen2.5-7B at matched scale; scale axis
Qwen2.5 7B→14B→32B. Tasks: HAR-3cls (LAYING, WALKING_UPSTAIRS, LIE_TO_SIT;
58 items/class) and HAR-2cls (WALKING, STANDING; 100 items/class), identical
items across arms. Greedy decoding (T=0), frozen parser (calibration with
inter-rater agreement reported). Headline metric: raw accuracy with
abstention scored incorrect; conditional accuracy and abstention rate always
reported alongside.

## Predictions
P1 (contradiction vs motion; 2-cls conflict arms, fully randomized format):
Motion-veto is supported iff the motion-bearing channel is chosen in >=65% of
answered items in BOTH transplant directions AND abstention is within +10 pts
of the consistent reference arm. Inconsistency-handling is supported iff
abstention >= 2x the consistent reference AND answered choices split 45-55%.
Any other pattern is reported as mixed and the claim limited.

P2 (ceiling; interpretive, not a test): the consistent_swap arm's
donor-prediction rate is the ceiling; all conflict-arm rates are interpreted
relative to it; no absolute channel claims.

P3 (demonstration leakage): per model, if the 95% paired-bootstrap CI of
[conditional accuracy(their demos) - conditional accuracy(heldout_rand)] lies
within +/-5 pts, we conclude no leakage benefit. Raw accuracy and abstention
reported alongside. No directional prior at larger scales.

P4 (matched-access floor): the nearest-exemplar classifier (= 1-NN =
nearest-centroid with one demo per class) on the 12 prompt-visible statistics
must reach >=85% on HAR-3cls AND >= the best LLM arm per model; otherwise the
capability-floor claim is withdrawn from the abstract.

P5 (binding vs copying): per model, follows-printed-label <=40% AND positive
conditional shuffle cost => demonstrations work through label-data binding,
not copying. Any model >50% follows-printed-label is declared a copier and
the binding claim scoped to the others.

P6 (scale; Qwen2.5 7B->14B->32B): the pattern "LAYING is predicted in <15% of
conflict items where LAYING is one side" persists at 32B; falsified if >=30%.
Directional: LIE_TO_SIT-as-posture misreadings decline with scale.

P7 (position vs semantics; their_full vs their_full_perm, 3-cls): over
answered items in the permuted arm, label excess = P(pred=LIE_TO_SIT) - 1/3
and position excess = P(pred = option shown third) - 1/3. The label-semantics
claim is supported iff label excess exceeds position excess with a 95% paired
bootstrap CI excluding zero; if position excess >= label excess, the
semantics claim is withdrawn.

## Statistical plan
Identical test items across arms (paired design). McNemar for pairwise arm
accuracy; paired bootstrap (2,000 resamples, 95% CIs) for deltas;
Holm-Bonferroni across the confirmatory families P1, P3-P7. Equivalence
claims (P3) judged by the CI falling inside the +/-5 pt band. Amendments only
via prereg/AMENDMENTS.md; no silent edits.

## Pilot caveats
- Pilot conflict_stats prompts carried whitespace drift on two gyro stats lines, and the pilot parser could false-positive LAYING on embedded substrings; both fixed here — pilot numbers remain exploratory-only.
