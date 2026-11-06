"""Meta-derived P-metrics on synthetic records with known answers (CPU only)."""

from pathlib import Path

from sensorllm.analysis import tables as T

TASK = Path("configs/tasks/har3.yaml")
C = ["LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"]


def _run(records):
    m = {"task_cfg": str(TASK), "config_hashes": {"task_cfg": T._sha256(TASK)}}
    return T.Run(Path("synthetic"), m, records)


def _rec(arm, gt, i, pred, meta=None):
    return {"arm": arm, "gt": gt, "i": i, "pred": pred, "meta": meta or {}, "reply": "",
            "parse_error": None}


def test_p5_follows_printed_label_uses_inverse_label_map():
    # printed LIE_TO_SIT shows LAYING data -> for gt LAYING, copying means pred LIE_TO_SIT.
    lm = {"LAYING": "WALKING_UPSTAIRS", "WALKING_UPSTAIRS": "LIE_TO_SIT", "LIE_TO_SIT": "LAYING"}
    recs = []
    for k, pred in enumerate(["LIE_TO_SIT", "LAYING", "WALKING_UPSTAIRS", None]):
        recs += [_rec("demos_only_shuffled", "LAYING", k + 1, pred, {"label_map": lm}),
                 _rec("demos_only", "LAYING", k + 1, "LAYING")]
    out = T.p5(T.Paired(_run(recs)))
    assert out["n_follows"] == 1
    assert out["n_answered"] == 3
    assert out["fpl_answered"]["est"] == 1 / 3
    assert out["p_gt"] == 1 / 4
    assert out["p_third"] == 1 / 4


def test_p7_position_is_third_shown_option_over_answered():
    perms = [["LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"],
             ["LIE_TO_SIT", "LAYING", "WALKING_UPSTAIRS"]]
    recs = []
    for k in range(20):
        perm = perms[k % 2]
        recs += [_rec("their_full_perm", "LAYING", k + 1, perm[2], {"perm": perm}),
                 _rec("their_full", "LAYING", k + 1, "LAYING")]
    recs.append(_rec("their_full_perm", "LAYING", 21, None, {"perm": perms[0]}))
    recs.append(_rec("their_full", "LAYING", 21, "LAYING"))
    out = T.p7(T.Paired(_run(recs)))
    assert out["n_answered"] == 20
    assert abs(out["position_excess"]["est"] - (1 - 1 / 3)) < 1e-12
    assert abs(out["label_excess"]["est"] - (0.5 - 1 / 3)) < 1e-12
    assert out["verdict"].startswith("semantics claim withdrawn")


def test_conflict_rates_partition():
    recs = [_rec("conflict_stats", "LAYING", 1, "WALKING_UPSTAIRS", {"stats_class": "WALKING_UPSTAIRS"}),
            _rec("conflict_stats", "LAYING", 2, "LIE_TO_SIT", {"stats_class": "WALKING_UPSTAIRS"}),
            _rec("conflict_stats", "LAYING", 3, None, {"stats_class": "WALKING_UPSTAIRS"})]
    p = T.Paired(_run(recs))
    r = T._rates(p.pred("conflict_stats"), p.gt(), T._donor(p, "conflict_stats"))
    assert (r["n_donor"], r["n_gt"], r["n_third"], r["n_abstain"]) == (1, 0, 1, 1)


def test_first_mention_diagnostic():
    assert T.first_mention("LAYING. Not walking upstairs.", C) == "LAYING"


TASK2 = Path("configs/tasks/har2.yaml")


def _run2(records):
    m = {"task_cfg": str(TASK2), "config_hashes": {"task_cfg": T._sha256(TASK2)}}
    return T.Run(Path("synthetic2"), m, records)


def _har2_records(walk_stats, walk_seq, ref_abstain=0):
    """20 items per gt; ``walk_*`` = number of WALKING preds per conflict arm (of 40)."""
    recs = []
    for arm, n_walk, key in (("conflict_stats_rand", walk_stats, "stats_class"),
                             ("conflict_seq_rand", walk_seq, "seq_class")):
        k = 0
        for gt, other in (("WALKING", "STANDING"), ("STANDING", "WALKING")):
            for i in range(1, 21):
                pred = "WALKING" if k < n_walk else "STANDING"
                k += 1
                recs.append(_rec(arm, gt, i, pred, {key: other, "order": [other, gt]}))
    for gt in ("WALKING", "STANDING"):
        for i in range(1, 21):
            pred = None if (gt == "WALKING" and i <= ref_abstain) else gt
            recs.append(_rec("seq_stats_rand", gt, i, pred, {"order": [gt, "STANDING"
                                                                     if gt == "WALKING"
                                                                     else "WALKING"]}))
    return recs


def test_p1_motion_veto_requires_both_directions():
    assert T.p1(T.Paired(_run2(_har2_records(30, 30))))["verdict"] == "motion-veto supported"
    assert T.p1(T.Paired(_run2(_har2_records(30, 20))))["verdict"].startswith("mixed")


def test_p1_spike_threshold_floor_is_5pts_when_reference_zero():
    out = T.p1(T.Paired(_run2(_har2_records(20, 20))))
    assert out["spike_threshold"] == 0.05
    assert out["verdict"].startswith("mixed")  # 50/50 split but no abstention spike
    out = T.p1(T.Paired(_run2(_har2_records(20, 20, ref_abstain=4))))
    assert abs(out["spike_threshold"] - 0.2) < 1e-12  # r = 4/40 -> 2r = 20 pts


def test_last_listed_uses_meta_order():
    recs = _har2_records(40, 0)
    p = T.Paired(_run2(recs))
    r = next(x for x in p.recs("conflict_stats_rand") if x["gt"] == "WALKING")
    assert T._order(r, p.cands) == ["STANDING", "WALKING"]
    r0 = {"gt": "STANDING", "meta": {}}
    assert T._order(r0, ["WALKING", "STANDING"]) == ["STANDING", "WALKING"]


def test_p6_metric_items_rate_and_verdict():
    """P6 [op] (paper/OPERATIONALIZATION.md, fixed before any 32B output): items of conflict_stats and
    conflict_seq where gt or donor is LAYING; rate = P(pred == LAYING) over items (abstention = not
    LAYING); verdict on the point estimate: <0.15 persists, >=0.30 falsified, else inconclusive."""
    from types import SimpleNamespace

    from sensorllm.analysis import tables as T

    recs = []
    donor = {"LAYING": "WALKING_UPSTAIRS", "WALKING_UPSTAIRS": "LIE_TO_SIT", "LIE_TO_SIT": "LAYING"}
    for arm, key in (("conflict_stats", "stats_class"), ("conflict_seq", "seq_class")):
        for gt in ("LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"):
            for i in range(1, 5):
                pred = "LAYING" if (gt == "LIE_TO_SIT" and i == 1) else (None if i == 2 else gt)
                recs.append({"arm": arm, "gt": gt, "i": i, "pred": pred, "correct": pred == gt,
                             "meta": {key: donor[gt]}})
    for gt in ("LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT"):
        for i in range(1, 5):
            pred = "LAYING" if (gt == "LIE_TO_SIT" and i in (1, 2)) else gt
            recs.append({"arm": "their_full", "gt": gt, "i": i, "pred": pred, "correct": pred == gt,
                         "meta": {}})
    from pathlib import Path
    cfg = Path("configs/tasks/har3.yaml")
    run = SimpleNamespace(records=recs, name="fake", path=None,
                          manifest={"task_cfg": str(cfg), "config_hashes": {"task_cfg": T._sha256(cfg)}})
    v = T.p6_metric(T.Paired(run))
    # LAYING-side items: gt LAYING (4/arm) + gt LIE_TO_SIT (donor LAYING, 4/arm) = 16
    assert v["n"] == 16
    # LAYING predicted: gt LAYING i=1,3,4 (i=2 abstains) x2 arms = 6; gt LTS i=1 x2 arms = 2 -> 8/16
    assert abs(v["rate"]["est"] - 0.5) < 1e-12 and v["n_laying"] == 8
    assert abs(v["rate_answered"] - 8 / 12) < 1e-12
    assert abs(v["lts_as_laying_their_full"] - 0.5) < 1e-12
    assert T.p6_verdict(0.149) == "pattern persists (LAYING < 15% of LAYING-side conflict items)"
    assert T.p6_verdict(0.30) == "falsified (LAYING >= 30% of LAYING-side conflict items)"
    assert T.p6_verdict(0.2).startswith("inconclusive")
