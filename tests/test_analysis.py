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
