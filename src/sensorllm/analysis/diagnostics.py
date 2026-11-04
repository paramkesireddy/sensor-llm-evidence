"""Descriptive, NON-REGISTERED diagnostics computed from runs/ JSONL (no new generations).

None of these quantities is a prereg P-metric; none feeds a verdict or the Holm family.
They exist to characterise the instrument and are reported as descriptive only.

- ``consistent_swap_by_donor``: per donor class, P(pred == donor / gt / third / abstain) with
  item-bootstrap CIs (sensorllm.stats conventions), PLUS the number of distinct prompts
  (by prompt_sha256) the row actually contains and the prediction counts per distinct
  prompt. The swap arm uses the seq_stats frame (no demos/role/CoT) and one donor segment
  per (donor class, test-user != donor-user) — so a row's 58 items can share very few
  distinct prompts; item-level CIs then describe repeated decoding of the same input,
  not 58 independent inputs.
- ``donor_lengths``: for each distinct donor segment, its length (number of samples as
  printed in each sequence line) beside the class median over all loaded segments.
- ``identical_prompt_disagreement``: groups of records with byte-identical prompts
  (prompt_sha256) across ALL arms of a run, and how many groups received >1 distinct
  parsed prediction under greedy decoding.
- ``option_position``: for randomized 2-cls arms, P(pred == first-listed option) and
  P(pred == last-listed option), over all items and over answered items, with CIs.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

import numpy as np

from sensorllm import stats as S
from sensorllm.analysis.tables import Paired, _ci_dict, _donor, _order

RANDOMIZED_2CLS = ("randorder_full", "seq_stats_rand", "conflict_stats_rand", "conflict_seq_rand")


def _prop(x: np.ndarray) -> dict[str, float]:
    x = x.astype(float)
    if len(x) == 0:
        return {"est": float("nan"), "lo": float("nan"), "hi": float("nan"),
                "n_undefined_resamples": 0}
    return _ci_dict(float(x.mean()), S.bootstrap(lambda idx: x[idx].mean(), len(x)))


def consistent_swap_by_donor(p: Paired) -> dict[str, Any]:
    arm = "consistent_swap"
    recs, pred, gt, donor = p.recs(arm), p.pred(arm), p.gt(), _donor(p, arm)
    out: dict[str, Any] = {}
    for d in p.cands:
        m = donor == d
        if not m.any():
            continue
        pr, g = pred[m], gt[m]
        ab = np.array([q is None for q in pr])
        is_d, is_g = pr == d, pr == g
        third = ~ab & ~is_d & ~is_g
        rows = [r for r, k in zip(recs, m, strict=True) if k]
        by_prompt: dict[str, dict[str, Any]] = {}
        for r in rows:
            e = by_prompt.setdefault(r["prompt_sha256"], {"donor_src": r["meta"]["donor_src"],
                                                          "n": 0, "preds": Counter()})
            e["n"] += 1
            e["preds"][str(r["pred"])] += 1
        gts = sorted(set(g))
        out[d] = {
            "gt": gts[0] if len(gts) == 1 else gts, "n": int(m.sum()),
            "p_donor": _prop(is_d), "p_gt": _prop(is_g), "p_third": _prop(third),
            "abstain": float(ab.mean()),
            "n_donor": int(is_d.sum()), "n_gt": int(is_g.sum()), "n_third": int(third.sum()),
            "n_distinct_prompts": len(by_prompt),
            "by_prompt": {k: {"donor_src": v["donor_src"], "n": v["n"],
                              "preds": dict(v["preds"])} for k, v in by_prompt.items()},
        }
    return out


def donor_lengths(p: Paired, data: Any, label2id: dict[str, int]) -> dict[str, Any]:
    """Length of each distinct consistent_swap donor segment vs its class median."""
    recs = p.recs("consistent_swap")
    out: dict[str, Any] = {}
    for d in p.cands:
        segs = data[label2id[d]]
        lens = [len(s.acc) for s in segs]
        srcs = {(r["meta"]["donor_src"]["exp"], r["meta"]["donor_src"]["user"]): r["prompt_sha256"]
                for r in recs if r["meta"]["donor_class"] == d}
        donors = {}
        for (exp, user), sha in sorted(srcs.items()):
            (seg,) = [s for s in segs if s.exp == exp and s.user == user][:1] or [None]
            if seg is None:
                raise ValueError(f"donor exp={exp} user={user} not found in class {d}")
            donors[f"exp{exp}_user{user}"] = {"length": len(seg.acc), "prompt_sha256": sha}
        out[d] = {"class_median_length": float(np.median(lens)), "class_n_segments": len(lens),
                  "class_min_length": int(min(lens)), "class_max_length": int(max(lens)),
                  "donors": donors}
    return out


def identical_prompt_disagreement(records: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        groups[r["prompt_sha256"]].append(r)
    multi = {k: v for k, v in groups.items() if len(v) > 1}
    disagree = {k: v for k, v in multi.items() if len({str(r["pred"]) for r in v}) > 1}
    return {
        "n_records": len(records), "n_distinct_prompts": len(groups),
        "n_prompts_served_more_than_once": len(multi),
        "n_records_in_repeated_prompts": sum(len(v) for v in multi.values()),
        "n_repeated_prompts_with_disagreeing_preds": len(disagree),
        "disagreeing": {k[:12]: {"arms": sorted({r["arm"] for r in v}),
                                 "preds": dict(Counter(str(r["pred"]) for r in v))}
                        for k, v in disagree.items()},
    }


def option_position(p: Paired) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for arm in RANDOMIZED_2CLS:
        if arm not in p.arms:
            continue
        recs = p.recs(arm)
        orders = [_order(r, p.cands) for r in recs]
        pred = np.array([r["pred"] for r in recs], dtype=object)
        first = np.array([o[0] for o in orders], dtype=object)
        last = np.array([o[-1] for o in orders], dtype=object)
        ans = np.array([q is not None for q in pred])
        gt_first = np.array([o[0] == r["gt"] for o, r in zip(orders, recs, strict=True)])
        out[arm] = {
            "n": len(recs), "n_answered": int(ans.sum()), "abstain": float(1 - ans.mean()),
            "p_first": _prop(pred == first), "p_last": _prop(pred == last),
            "p_first_answered": _prop((pred == first)[ans]),
            "p_last_answered": _prop((pred == last)[ans]),
            "p_gt_listed_first": float(gt_first.mean()),
        }
    return out
