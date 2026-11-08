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
- ``swap_windows`` (AMENDMENTS A3): one entry per distinct consistent_swap donor window
  (donor class + exp/user): n items served it, modal parsed label, its count, all counts.
- ``conflict_follow``: for HAR-3cls conflict_seq / conflict_stats, P(pred == donor class) over all
  items (abstention = not donor) with a 95% item-bootstrap CI; chance = 1/3 (abstract slot values).
- ``reorder_conditional``: gtfirst_full vs randorder_full restricted to the items whose
  randomized order actually moved gt out of first place, raw-accuracy delta with a paired
  item-bootstrap CI, plus the size of the complementary gt-still-first subset, and the
  byte-identical pairs' discordance split by direction (exact binomial p).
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


ABBR = {"LAYING": "LAY", "WALKING_UPSTAIRS": "WU", "LIE_TO_SIT": "LTS"}


def swap_windows(p: Paired) -> dict[str, Any]:
    """Per distinct consistent_swap window: modal label (ties broken alphabetically)."""
    out: dict[str, Any] = {}
    for d, v in consistent_swap_by_donor(p).items():
        for e in v["by_prompt"].values():
            key = f"{ABBR.get(d, d)}_exp{e['donor_src']['exp']}_user{e['donor_src']['user']}"
            if key in out:
                raise ValueError(f"window {key} served under two prompt hashes")
            modal = min(e["preds"].items(), key=lambda kv: (-kv[1], kv[0]))
            out[key] = {"donor": d, "n": e["n"], "modal": modal[0], "n_modal": modal[1],
                        "modal_abbr": ABBR.get(modal[0], modal[0]),
                        "n_labels": len(e["preds"]), "preds": e["preds"]}
    return out


def reorder_conditional(p: Paired, a: str = "gtfirst_full", b: str = "randorder_full"
                        ) -> dict[str, Any]:
    """acc(b) - acc(a) on subsets of the paired items (b = randorder_full has two seeded coins:
    option order and example-body swap; an item is byte-identical to a only if neither fired).

    - ``changed``: the rendered prompt differs from a's (prompt_sha256 differs);
    - ``gt_moved``: b's option order lists gt second;
    - ``identical``: byte-identical prompts; ``n_identical_discordant`` counts those whose
      two greedy predictions differ in correctness (the only way they enter McNemar);
      ``identical`` splits them by direction (n_a_only / n_b_only) and
      ``identical_direction_binom_p`` is the exact two-sided binomial p of that split
      under p = 1/2 (sensorllm.stats.mcnemar restricted to the identical pairs).
    """
    if a not in p.arms or b not in p.arms:
        return {}
    ra, rb = p.recs(a), p.recs(b)
    same = np.array([x["prompt_sha256"] == y["prompt_sha256"] for x, y in zip(ra, rb, strict=True)])
    moved = np.array([_order(r, p.cands)[0] != r["gt"] for r in rb])
    ca, cb = p.correct(a).astype(float), p.correct(b).astype(float)

    def delta(m: np.ndarray) -> dict[str, Any]:
        xa, xb = ca[m], cb[m]
        d = _ci_dict(float(xb.mean() - xa.mean()),
                     S.bootstrap(lambda idx: xb[idx].mean() - xa[idx].mean(), int(m.sum())))
        return {"n": int(m.sum()), "acc_a": float(xa.mean()), "acc_b": float(xb.mean()),
                "n_a_only": int(np.sum((xa == 1) & (xb == 0))),
                "n_b_only": int(np.sum((xa == 0) & (xb == 1))), "delta": d}

    return {"n": len(ra), "changed": delta(~same), "gt_moved": delta(moved),
            "n_identical": int(same.sum()),
            "n_identical_discordant": int(np.sum(same & (ca != cb))),
            "identical": delta(same) if same.any() else None,
            "identical_direction_binom_p": (S.mcnemar(ca[same] == 1, cb[same] == 1)[1]
                                            if same.any() else None),
            "delta_identical": float(cb[same].mean() - ca[same].mean()) if same.any() else None,
            "delta_all": float(cb.mean() - ca.mean())}


def conflict_follow(p: Paired) -> dict[str, Any]:
    """P(pred == donor class) over ALL items (abstention counts as not donor), item-bootstrap CI."""
    out: dict[str, Any] = {}
    for arm, key in (("conflict_seq", "seq_class"), ("conflict_stats", "stats_class")):
        if arm not in p.arms:
            continue
        recs = p.recs(arm)
        hit = np.array([r["pred"] is not None and r["pred"] == r["meta"][key] for r in recs], float)
        out[arm] = {"n": len(recs), "n_donor": int(hit.sum()),
                    "p_donor": _prop(hit)}
    return out
