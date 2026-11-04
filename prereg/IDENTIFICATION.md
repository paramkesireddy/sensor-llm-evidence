# Identification

| arm | identifies | holding fixed | residual confounds |
|-----|------------|---------------|--------------------|
| example-order invariant | in 3-cls, example position ⊥ gt (candidate order fixed) | — | label identity confounded with LIST POSITION |
| candidate-order permutation (their_full_perm; P7, advisor-approved 2026-11-03) | separates label-semantics from position effects | same items, same demos | adds one arm per model |
| gtfirst_full vs randorder_full (2-cls) | the TOTAL format-position leak: option order + example position, jointly (randorder_full rewrites all 4 option lists to a seeded order and, on an independent seeded coin, swaps the two example bodies; headers stay sequential) | same items, same demo segments, same slot whitespace | option-order and example-position effects not separated by this delta (meta.order / meta.example_swap allow a post-hoc split) |

## Rows added by prereg/AMENDMENTS.md A2 (descriptive documentation; no prediction or threshold changes)

Rows above this heading are as frozen at tag v0-prereg and are unchanged. Rows below describe
arms that were registered (prereg/PREREG.md; configs) but lacked an identification entry; each
restates what the arm's code (`sensorllm.runner` ARMS, `sensorllm.prompts.surgery`,
`sensorllm.demos`) does.

| arm | identifies | holding fixed | residual confounds |
|-----|------------|---------------|--------------------|
| their_full (3-cls) | the baseline render: reference for P4 clause 2 and P7 | — | all channels present at once |
| demos_only vs demos_only_heldout (3-cls; P3) | benefit of the baseline's adjacent-segment demos over one random demo per class from users other than the test user and user 1 | role and CoT removed in both; same test block, option lists, demo slots | heldout demos differ in subject AND in temporal adjacency; one seeded draw per item |
| demos_only_shuffled vs demos_only (3-cls; P5) | label-data binding vs printed-label copying: the same demo segments shown under a seeded derangement of the three labels (meta.label_map) | role and CoT removed; same demo data and test block | one of the two 3-derangements per item; demo position and label move together |
| seq_stats, stats_only, seq_only (3-cls) | test-block evidence without demos: raw sequences + statistics, statistics only, sequences only | role, demos and CoT removed in all three; same test item | removing a channel also shortens the prompt |
| conflict_stats / conflict_seq (3-cls) | which test-block channel drives the prediction when they disagree: statistics (resp. raw sequence) lines replaced by those of a donor segment | seq_stats frame (no role, demos, CoT); the other channel from the gt segment | donor = next class cyclically, first segment of a different user; one donor class per gt (meta.stats_class / meta.seq_class) |
| consistent_swap (3-cls; P2) | the ceiling: both test-block channels from the donor segment, so P(pred = donor) bounds conflict-arm donor rates | seq_stats frame; same donor rule as the conflict arms | donor class fixed per gt, so the ceiling is per (gt, donor) pair |
| seq_stats_rand (2-cls; P1 reference) | consistent reference for P1: seq_stats frame with both option lists in a seeded 50/50 GT-first/GT-second order (meta.order) | role, demos, CoT removed; test item | — |
| conflict_stats_rand / conflict_seq_rand (2-cls; P1) | motion-veto vs inconsistency handling: as conflict_stats / conflict_seq on 2 classes (donor = the other class) with seeded option order | seq_stats_rand frame and order rule | exactly one channel carries WALKING data, so "following motion" = pred == WALKING; direction = which channel was transplanted |
