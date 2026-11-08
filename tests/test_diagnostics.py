"""Descriptive (non-registered) diagnostics on synthetic records with known answers."""

from types import SimpleNamespace

import numpy as np
from test_analysis import C, _rec, _run, _run2

from sensorllm.analysis import diagnostics as D
from sensorllm.analysis import tables as T


def _cs(gt, i, pred, donor_cls, src, sha):
    r = _rec("consistent_swap", gt, i, pred, {"donor_class": donor_cls, "donor_src": src})
    r["prompt_sha256"] = sha
    return r


def _swap_records():
    recs = []
    for k, gt in enumerate(C):
        d = C[(k + 1) % 3]
        for i in range(10):
            src = {"exp": 3, "user": 2} if i < 2 else {"exp": 1, "user": 1}
            pred = gt if i < 2 else d  # minority prompt -> gt, majority prompt -> donor
            recs.append(_cs(gt, i, pred, d, src, f"{d}-{src['exp']}"))
    return recs


def test_consistent_swap_by_donor_counts_distinct_prompts_and_partitions():
    out = D.consistent_swap_by_donor(T.Paired(_run(_swap_records())))
    assert set(out) == set(C)
    for d, v in out.items():
        assert v["gt"] == C[(C.index(d) - 1) % 3]
        assert v["n"] == 10 and v["n_distinct_prompts"] == 2
        assert (v["n_donor"], v["n_gt"], v["n_third"]) == (8, 2, 0)
        assert abs(v["p_donor"]["est"] + v["p_gt"]["est"] + v["p_third"]["est"]
                   + v["abstain"] - 1) < 1e-12
        assert sorted(e["n"] for e in v["by_prompt"].values()) == [2, 8]


def test_identical_prompt_disagreement_counts_only_repeated_prompts():
    recs = [{"arm": "a", "prompt_sha256": "x", "pred": "L"},
            {"arm": "b", "prompt_sha256": "x", "pred": "W"},
            {"arm": "a", "prompt_sha256": "y", "pred": "L"},
            {"arm": "a", "prompt_sha256": "y", "pred": "L"},
            {"arm": "a", "prompt_sha256": "z", "pred": None}]
    v = D.identical_prompt_disagreement(recs)
    assert v["n_distinct_prompts"] == 3 and v["n_prompts_served_more_than_once"] == 2
    assert v["n_records_in_repeated_prompts"] == 4
    assert v["n_repeated_prompts_with_disagreeing_preds"] == 1
    assert v["disagreeing"]["x"]["arms"] == ["a", "b"]


def test_option_position_first_plus_last_plus_abstain_is_one():
    recs = []
    for gt, other in (("WALKING", "STANDING"), ("STANDING", "WALKING")):
        for i in range(10):
            order = [gt, other] if i % 2 else [other, gt]
            pred = None if i == 0 else order[0] if i < 7 else order[1]
            recs.append(_rec("randorder_full", gt, i, pred, {"order": order}))
    v = D.option_position(T.Paired(_run2(recs)))["randorder_full"]
    assert abs(v["p_first"]["est"] - 12 / 20) < 1e-12
    assert abs(v["p_last"]["est"] - 6 / 20) < 1e-12
    assert abs(v["p_first"]["est"] + v["p_last"]["est"] + v["abstain"] - 1) < 1e-12
    assert abs(v["p_first_answered"]["est"] - 12 / 18) < 1e-12
    assert v["p_gt_listed_first"] == 0.5


def test_donor_lengths_reports_each_distinct_donor_and_class_median():
    seg = lambda e, u, n: SimpleNamespace(exp=e, user=u, acc=np.zeros((n, 3)))
    data = {0: [seg(1, 1, 10), seg(3, 2, 20), seg(4, 5, 40)],
            1: [seg(1, 1, 7), seg(3, 2, 9)], 2: [seg(1, 1, 3), seg(3, 2, 5)]}
    l2i = dict(zip(C, range(3), strict=True))
    out = D.donor_lengths(T.Paired(_run(_swap_records())), data, l2i)
    assert out["LAYING"]["class_median_length"] == 20
    assert out["LAYING"]["donors"] == {"exp1_user1": {"length": 10, "prompt_sha256": "LAYING-1"},
                                       "exp3_user2": {"length": 20, "prompt_sha256": "LAYING-3"}}


def test_swap_windows_one_entry_per_distinct_window_with_modal_label():
    out = D.swap_windows(T.Paired(_run(_swap_records())))
    assert len(out) == 6
    for d in C:
        major = out[f"{D.ABBR[d]}_exp1_user1"]
        minor = out[f"{D.ABBR[d]}_exp3_user2"]
        assert (major["n"], major["modal"], major["n_modal"]) == (8, d, 8)
        assert (minor["n"], minor["n_modal"], minor["n_labels"]) == (2, 2, 1)
        assert minor["modal"] == C[(C.index(d) - 1) % 3]


def test_reorder_conditional_splits_changed_moved_and_identical():
    recs = []
    for gt, other in (("WALKING", "STANDING"), ("STANDING", "WALKING")):
        for i in range(10):
            ga = _rec("gtfirst_full", gt, i, gt, {"order": [gt, other]})
            ga["prompt_sha256"] = f"{gt}{i}"
            moved, swapped = i % 2 == 0, i in (1, 3)
            order = [other, gt] if moved else [gt, other]
            pred = other if (moved and i < 6) or i == 9 else gt  # i == 9: identical, discordant
            rb = _rec("randorder_full", gt, i, pred, {"order": order})
            rb["prompt_sha256"] = f"{gt}{i}" + ("x" if moved or swapped else "")
            recs += [ga, rb]
    v = D.reorder_conditional(T.Paired(_run2(recs)))
    assert v["gt_moved"]["n"] == 10 and abs(v["gt_moved"]["delta"]["est"] + 0.6) < 1e-12
    assert v["changed"]["n"] == 14 and abs(v["changed"]["delta"]["est"] + 6 / 14) < 1e-12
    assert (v["n_identical"], v["n_identical_discordant"]) == (6, 2)
    # identical discordant: i == 9 (both gts), gtfirst correct, randorder wrong
    assert (v["identical"]["n_a_only"], v["identical"]["n_b_only"]) == (2, 0)
    assert abs(v["identical_direction_binom_p"] - 0.5) < 1e-12  # exact two-sided, 2 of 2
    assert abs(v["delta_all"] + 8 / 20) < 1e-12


def test_conflict_follow_counts_abstention_as_not_donor():
    recs = []
    for arm, key in (("conflict_seq", "seq_class"), ("conflict_stats", "stats_class")):
        for i, pred in enumerate(["WALKING_UPSTAIRS", None, "LAYING", "WALKING_UPSTAIRS"], 1):
            recs.append({"arm": arm, "gt": "LAYING", "i": i, "pred": pred, "correct": pred == "LAYING",
                         "meta": {key: "WALKING_UPSTAIRS"}})
    v = D.conflict_follow(T.Paired(_run(recs)))
    assert v["conflict_seq"]["n"] == 4 and v["conflict_seq"]["n_donor"] == 2
    assert abs(v["conflict_seq"]["p_donor"]["est"] - 0.5) < 1e-12
