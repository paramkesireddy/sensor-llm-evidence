"""sensorllm.analysis.calibration: validation refusals, kappa, consensus, census."""

import pytest

from sensorllm.analysis import calibration as C

C3 = "LAYING / WALKING_UPSTAIRS / LIE_TO_SIT / ABSTAIN"
C2 = "WALKING / STANDING / ABSTAIN"


def _row(i, lab, cands=C3):
    return {"item_id": i, "task": "x", "candidate_labels": cands, "reply_text": f"r{i}",
            "human_label": lab}


def test_kappa_known_value():
    # 2x2: po = 0.7, pe = 0.5*0.6 + 0.5*0.4 = 0.5 -> kappa 0.4
    a = ["Y"] * 5 + ["N"] * 5
    b = ["Y"] * 4 + ["N"] + ["Y"] * 2 + ["N"] * 3
    assert abs(C.kappa(a, b) - 0.4) < 1e-12
    assert C.kappa(["Y"] * 3, ["Y"] * 3) != C.kappa(["Y"] * 3, ["Y"] * 3)  # pe == 1 -> nan


def test_validate_refuses_invalid_label_and_changed_cells():
    with pytest.raises(ValueError, match="invalid label 'WALKING'"):
        C.validate([_row("1", "WALKING")], [_row("1", "LAYING")], ["1"])
    b = _row("1", "LAYING")
    b["reply_text"] = "edited"
    with pytest.raises(ValueError, match="non-label cells differ"):
        C.validate([_row("1", "LAYING")], [b], ["1"])
    with pytest.raises(ValueError, match="item_ids differ"):
        C.validate([_row("1", "LAYING")], [_row("1", "LAYING")], ["1", "2"])


def test_analyse_consensus_and_census():
    key = [{"id": f"s{j}", "source": "sample_60"} for j in range(6)] + \
          [{"id": f"c{j}", "source": "abstention_census"} for j in range(3)]
    A = ["LAYING", "LAYING", "WALKING_UPSTAIRS", "WALKING", "STANDING", "ABSTAIN",
         "ABSTAIN", "LAYING", "ABSTAIN"]
    B = ["LAYING", "LIE_TO_SIT", "WALKING_UPSTAIRS", "WALKING", "STANDING", "ABSTAIN",
         "ABSTAIN", "LAYING", "LAYING"]
    cands = [C3, C3, C3, C2, C2, C3, C3, C3, C3]
    ra = [_row(k["id"], x, c) for k, x, c in zip(key, A, cands, strict=True)]
    rb = [_row(k["id"], x, c) for k, x, c in zip(key, B, cands, strict=True)]
    pp = {"s0": "LAYING", "s1": "LAYING", "s2": "LAYING", "s3": "WALKING", "s4": "STANDING",
          "s5": None, "c0": None, "c1": None, "c2": None}
    v = C.analyse(ra, rb, key, pp)
    s = v["sample60"]
    assert (s["n_consensus"], s["n_labeler_disagree"], s["n_parser_matches_consensus"]) == (5, 1, 4)
    assert s["disagreements"] == [{"item_id": "s1", "A": "LAYING", "B": "LIE_TO_SIT"}]
    assert s["kappa_A_B"]["n_agree"] == 5 and s["kappa_A_parser"]["n_agree"] == 5
    c = v["census"]
    assert (c["n_A_abstain"], c["n_B_abstain"], c["n_both_abstain"]) == (2, 1, 1)
    assert (c["n_consensus"], c["n_parser_matches_consensus"]) == (2, 1)
    assert c["consensus_non_abstain"] == [{"item_id": "c1", "label": "LAYING"}]
    with pytest.raises(ValueError, match="census item"):
        C.analyse(ra, rb, key, {**pp, "c0": "LAYING"})


def test_extension_gate_per_model():
    key = [{"id": f"x{j}", "model": "m1" if j < 4 else "m2",
            "stratum": "divergent" if j % 2 == 0 else "non_divergent"} for j in range(8)]
    A = ["LAYING", "LAYING", "WALKING_UPSTAIRS", "LIE_TO_SIT", "LAYING", "LAYING", "LAYING", "ABSTAIN"]
    B = ["LAYING", "LAYING", "WALKING_UPSTAIRS", "LAYING", "LAYING", "LAYING", "LAYING", "ABSTAIN"]
    ra = [_row(k["id"], x) for k, x in zip(key, A, strict=True)]
    rb = [_row(k["id"], x) for k, x in zip(key, B, strict=True)]
    parser = {"x0": "LIE_TO_SIT", "x1": "LAYING", "x2": "WALKING_UPSTAIRS", "x3": "LAYING",
              "x4": "LAYING", "x5": "LAYING", "x6": "LAYING", "x7": None}
    s2 = {"x0": "LAYING", "x1": "LAYING", "x2": "LAYING", "x3": "LAYING",
          "x4": "WALKING_UPSTAIRS", "x5": "WALKING_UPSTAIRS", "x6": "LAYING", "x7": None}
    v = C.analyse_extension(ra, rb, ra, key, parser, s2)
    g1, g2 = v["gate"]["m1"], v["gate"]["m2"]
    assert (g1["n_consensus"], g1["n_parser_match"], g1["n_s2_match"]) == (3, 2, 2)
    assert (g1["n_s2_only"], g1["n_parser_only"], g1["s2_validated"]) == (1, 1, 1)
    assert (g2["n_consensus"], g2["n_parser_match"], g2["n_s2_match"], g2["s2_validated"]) == (4, 4, 2, 0)
    assert g1["by_stratum"]["divergent"] == {"n_consensus": 2, "n_parser_match": 1, "n_s2_match": 1}
    assert v["disagreements"] == [{"item_id": "x3", "A": "LIE_TO_SIT", "B": "LAYING"}]
    assert v["both_scorers_wrong"] == []
    blank = [dict(r, reply_text="edited") for r in ra]
    with pytest.raises(ValueError, match="differ from the blank"):
        C.analyse_extension(ra, rb, blank, key, parser, s2)
