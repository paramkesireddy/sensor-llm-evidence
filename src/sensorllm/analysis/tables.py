"""Build paper tables strictly from runs/ JSONL with MANIFEST.json.

Every function takes a loaded, verified ``Run`` (MANIFEST present, status complete,
results_sha256 matches the JSONL, clean tree, run_type confirmatory) and returns plain
dicts; the CLI (scripts/make_results.py) renders them and keys every number to its run.

Operationalization of the frozen prereg (prereg/PREREG.md) — choices the prereg text does
not spell out are marked [op]:
- Items are paired by ``(gt, i)``; every arm in a run must cover the identical item set.
- Raw accuracy = pred == gt over all items (abstain = wrong); conditional = over answered.
- Bootstrap: sensorllm.stats conventions (item resampling, 2,000, seed 0, percentile 95%).
- P3: delta = cond(demos_only) - cond(demos_only_heldout). Inside (-5, +5) pts -> "no
  leakage benefit"; CI lo > 0 -> "leakage benefit"; otherwise "inconclusive".
  [op] Holm input: TOST-style bootstrap equivalence p (p < .05 iff CI inside the band).
- P5: follows-printed-label = pred == the printed label whose example carries the gt-class
  data (label_map[printed] == gt), over all items and over answered items [op: verdict
  uses answered items, as P7 does]; shuffle cost = cond(demos_only) - cond(shuffled).
  Copier iff FPL > 50%; binding supported iff FPL <= 40% AND cost CI lo > 0 [op: "positive"
  read as CI excluding 0]; FPL <= 40% with cost CI spanning 0 -> "binding not established";
  else "not supported". [op] Holm input: two-sided bootstrap p of the cost.
- P7: over answered items of their_full_perm, label excess = P(pred=LIE_TO_SIT) - 1/3,
  position excess = P(pred = perm[2]) - 1/3; difference CI by bootstrap over those items.
  Supported iff CI lo > 0; withdrawn iff position excess >= label excess; else "not
  supported (CI includes 0)". [op] Holm input: two-sided bootstrap p of the difference.
- P2 ceiling = P(pred == donor_class) in consistent_swap (all items), per (gt, donor) pair
  and pooled. Conflict arms reported relative to it; no P1 verdict on 3-cls.
- P1 (HAR-2cls; definitions set by the PI 2026-11-03, abstention clause per
  prereg/AMENDMENTS.md A1): reference arm = seq_stats_rand (abstention r). In each conflict
  item exactly one channel carries WALKING's data, so following motion = pred == WALKING
  over answered items, per conflict arm (= transplant direction). Motion-veto iff
  P(WALKING | answered) >= 65% in BOTH arms AND each arm's abstention <= r + 10 pts.
  Inconsistency-handling iff abstention >= max(2r, 5 pts) AND P(WALKING | answered) in
  [45%, 55%] [op: in both arms, mirroring "BOTH" in motion-veto]. Else "mixed".
  [op] Holm input: intersection-union p for motion-veto = max over the two arms of the
  exact one-sided binomial p for H0: P(WALKING | answered) <= 0.65.
- P4 clause 2 [op]: "best LLM arm" = highest raw accuracy among arms whose test block is
  the item's own data (excludes conflict_stats, conflict_seq, consistent_swap, whose
  pred == gt is not an accuracy).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from sensorllm import stats as S
from sensorllm.parsing import _pattern, _strip_option_echoes, normalize

DONOR_ARMS = {"conflict_stats": "stats_class", "conflict_seq": "seq_class",
              "consistent_swap": "donor_class",
              "conflict_stats_rand": "stats_class", "conflict_seq_rand": "seq_class"}
NOT_ACCURACY_ARMS = set(DONOR_ARMS)
MOTION = "WALKING"
P1_REF = "seq_stats_rand"
P1_ARMS = ("conflict_stats_rand", "conflict_seq_rand")
EQUIV_MARGIN = 0.05
LIE_TO_SIT = "LIE_TO_SIT"


@dataclass
class Run:
    path: Path
    manifest: dict[str, Any]
    records: list[dict[str, Any]]

    @property
    def name(self) -> str:
        return self.path.name


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_run(run_dir: Path, require_confirmatory: bool = True) -> Run:
    """Load a run, refusing anything without a complete, hash-matching MANIFEST."""
    run_dir = Path(run_dir)
    mpath, rpath = run_dir / "MANIFEST.json", run_dir / "results.jsonl"
    if not mpath.exists():
        raise ValueError(f"{run_dir}: no MANIFEST.json")
    m = json.loads(mpath.read_text())
    if m.get("status") != "complete":
        raise ValueError(f"{run_dir}: status {m.get('status')!r}, not complete")
    if m.get("results_sha256") != _sha256(rpath):
        raise ValueError(f"{run_dir}: results.jsonl sha256 does not match MANIFEST")
    if m.get("git_dirty"):
        raise ValueError(f"{run_dir}: produced from a dirty tree")
    if require_confirmatory and m.get("run_type") != "confirmatory":
        raise ValueError(f"{run_dir}: run_type {m.get('run_type')!r}, not confirmatory")
    recs = [json.loads(line) for line in rpath.read_text().splitlines() if line.strip()]
    return Run(run_dir, m, recs)


def load_runs(runs_root: Path) -> pd.DataFrame:
    """Load all complete, manifested LLM run records; refuse runs lacking a MANIFEST.json."""
    frames = []
    for d in sorted(Path(runs_root).iterdir()):
        if not d.is_dir():
            continue
        if not (d / "MANIFEST.json").exists():
            raise ValueError(f"{d}: no MANIFEST.json")
        m = json.loads((d / "MANIFEST.json").read_text())
        if m.get("status") != "complete" or m.get("kind") == "classical":
            continue
        run = load_run(d, require_confirmatory=False)
        df = pd.DataFrame(run.records)
        df["run"], df["git_sha"], df["run_type"] = run.name, m["git_sha"], m["run_type"]
        frames.append(df)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


# ---------------------------------------------------------------- paired item structure
class Paired:
    """Per-arm records aligned on a common item order (gt in task class order, then i)."""

    def __init__(self, run: Run):
        self.cands: list[str] = _classes_from(run)
        by_arm: dict[str, dict[tuple[str, int], dict]] = {}
        for r in run.records:
            by_arm.setdefault(r["arm"], {})[(r["gt"], r["i"])] = r
        keys = {a: set(d) for a, d in by_arm.items()}
        first = next(iter(keys.values()))
        if any(k != first for k in keys.values()):
            raise ValueError("arms do not share an identical item set")
        self.items = sorted(first, key=lambda k: (self.cands.index(k[0]), k[1]))
        self.arms = list(by_arm)
        self._by = by_arm

    def recs(self, arm: str) -> list[dict]:
        return [self._by[arm][k] for k in self.items]

    def pred(self, arm: str) -> np.ndarray:
        return np.array([r["pred"] for r in self.recs(arm)], dtype=object)

    def gt(self) -> np.ndarray:
        return np.array([k[0] for k in self.items], dtype=object)

    def correct(self, arm: str) -> np.ndarray:
        return self.pred(arm) == self.gt()

    def answered(self, arm: str) -> np.ndarray:
        return np.array([p is not None for p in self.pred(arm)])


def _classes_from(run: Run) -> list[str]:
    """Task classes from the task config, verified against the run's recorded config hash."""
    import yaml

    cfg = Path(run.manifest["task_cfg"])
    if _sha256(cfg) != run.manifest["config_hashes"]["task_cfg"]:
        raise ValueError(f"{cfg} changed since {run.name} (config hash mismatch)")
    return list(yaml.safe_load(cfg.read_text())["classes"])


def _cond(correct: np.ndarray, answered: np.ndarray, idx: np.ndarray) -> float:
    a = answered[idx]
    return float(correct[idx][a].mean()) if a.any() else float("nan")


def _ci_dict(point: float, dist: np.ndarray) -> dict[str, float]:
    lo, hi = S.percentile_ci(dist)
    return {"est": point, "lo": lo, "hi": hi, "n_undefined_resamples": int(np.isnan(dist).sum())}


# ---------------------------------------------------------------- tables / P-metrics
def arm_table(p: Paired) -> list[dict[str, Any]]:
    rows = []
    for arm in p.arms:
        c, a = p.correct(arm), p.answered(arm)
        summ = S.accuracy_summary(list(p.pred(arm)), list(p.gt()))
        dist = S.bootstrap(lambda idx, c=c: c[idx].mean(), len(c))
        lo, hi = S.percentile_ci(dist)
        n_parse_err = sum(r["parse_error"] is not None for r in p.recs(arm))
        rows.append({"arm": arm, **summ, "raw_acc_lo": lo, "raw_acc_hi": hi,
                     "n_parse_error": n_parse_err, "answered_check": int(a.sum())})
    return rows


def p3(p: Paired) -> dict[str, Any]:
    ca, aa = p.correct("demos_only"), p.answered("demos_only")
    cb, ab = p.correct("demos_only_heldout"), p.answered("demos_only_heldout")
    allidx = np.arange(len(ca))
    point = _cond(ca, aa, allidx) - _cond(cb, ab, allidx)
    dist = S.bootstrap(lambda idx: _cond(ca, aa, idx) - _cond(cb, ab, idx), len(ca))
    ci = _ci_dict(point, dist)
    if -EQUIV_MARGIN < ci["lo"] and ci["hi"] < EQUIV_MARGIN:
        verdict = "no leakage benefit (CI inside +/-5 pts)"
    elif ci["lo"] > 0:
        verdict = "leakage benefit (CI > 0)"
    else:
        verdict = "inconclusive (CI not inside +/-5 pts and not > 0)"
    raw = S.paired_bootstrap_delta(cb, ca)  # raw(demos_only) - raw(heldout)
    return {"delta_cond": ci, "delta_raw": dict(zip(("est", "lo", "hi"), raw, strict=True)),
            "p_holm_input": S.bootstrap_p_equivalence(dist, EQUIV_MARGIN),
            "p_holm_input_kind": "bootstrap equivalence (TOST, margin 5 pts)",
            "verdict": verdict}


def p5(p: Paired) -> dict[str, Any]:
    recs = p.recs("demos_only_shuffled")
    pred, gt = p.pred("demos_only_shuffled"), p.gt()
    printed_for_gt = np.array(
        [next(pl for pl, true in r["meta"]["label_map"].items() if true == g)
         for r, g in zip(recs, gt, strict=True)], dtype=object)
    follows = pred == printed_for_gt
    ans = p.answered("demos_only_shuffled")
    fpl_all = float(follows.mean())
    fpl_ans = float(follows[ans].mean()) if ans.any() else float("nan")
    fpl_ans_dist = S.bootstrap(
        lambda idx: follows[idx][ans[idx]].mean() if ans[idx].any() else np.nan, len(follows))
    ca, aa = p.correct("demos_only"), p.answered("demos_only")
    cs, as_ = p.correct("demos_only_shuffled"), ans
    allidx = np.arange(len(ca))
    cost_point = _cond(ca, aa, allidx) - _cond(cs, as_, allidx)
    cost_dist = S.bootstrap(lambda idx: _cond(ca, aa, idx) - _cond(cs, as_, idx), len(ca))
    cost = _ci_dict(cost_point, cost_dist)
    if fpl_ans > 0.50:
        verdict = "copier (follows-printed-label > 50%)"
    elif fpl_ans <= 0.40 and cost["lo"] > 0:
        verdict = "binding supported (FPL <= 40% and shuffle cost CI > 0)"
    elif fpl_ans <= 0.40 and cost["est"] > 0:
        verdict = "binding not established (FPL <= 40%, cost > 0 but CI includes 0)"
    else:
        verdict = ("binding not supported (FPL <= 50% so not a copier; FPL > 40% or shuffle "
                   "cost <= 0)")
    return {"fpl_all": fpl_all, "fpl_answered": _ci_dict(fpl_ans, fpl_ans_dist),
            "n_follows": int(follows.sum()), "n_answered": int(ans.sum()), "n": len(follows),
            "p_gt": float((pred == gt).mean()),
            "p_third": float(np.mean([(q is not None) and q != g and q != f
                                      for q, g, f in zip(pred, gt, printed_for_gt,
                                                         strict=True)])),
            "shuffle_cost_cond": cost,
            "p_holm_input": S.bootstrap_p_two_sided(cost_dist, 0.0),
            "p_holm_input_kind": "two-sided bootstrap p, shuffle cost != 0",
            "verdict": verdict}


def _rates(pred: np.ndarray, gt: np.ndarray, donor: np.ndarray) -> dict[str, Any]:
    n = len(pred)
    ab = np.array([q is None for q in pred])
    is_d, is_g = pred == donor, pred == gt
    third = ~ab & ~is_d & ~is_g
    return {"n": n, "p_donor": float(is_d.mean()), "p_gt": float(is_g.mean()),
            "p_third": float(third.mean()), "abstain": float(ab.mean()),
            "n_donor": int(is_d.sum()), "n_gt": int(is_g.sum()), "n_third": int(third.sum()),
            "n_abstain": int(ab.sum())}


def _donor(p: Paired, arm: str) -> np.ndarray:
    return np.array([r["meta"][DONOR_ARMS[arm]] for r in p.recs(arm)], dtype=object)


P6_LOW, P6_HIGH = 0.15, 0.30


def p6_verdict(rate: float) -> str:
    """Frozen P6 thresholds on the point estimate (paper/OPERATIONALIZATION.md, P6 [op])."""
    if rate < P6_LOW:
        return "pattern persists (LAYING < 15% of LAYING-side conflict items)"
    if rate >= P6_HIGH:
        return "falsified (LAYING >= 30% of LAYING-side conflict items)"
    return "inconclusive (15% <= LAYING < 30% of LAYING-side conflict items)"


def p6_metric(p: Paired) -> dict[str, Any]:
    """P6 [op], fixed before any Qwen2.5-32B output: over conflict_stats + conflict_seq items whose
    kept class (gt) or donor class is LAYING, rate = P(pred == LAYING) with abstention counted as not
    LAYING; 95% item-bootstrap CI (items resampled jointly across the two arms). Also the answered-only
    rate and, for the descriptive directional clause, P(pred == LAYING | their_full, gt = LIE_TO_SIT)."""
    gt = p.gt()
    masks, laying, answered = [], [], []
    for arm in ("conflict_stats", "conflict_seq"):
        side = (gt == "LAYING") | (_donor(p, arm) == "LAYING")
        pred = p.pred(arm)
        masks.append(side)
        laying.append(np.array([x == "LAYING" for x in pred]))
        answered.append(np.array([x is not None for x in pred]))
    m = np.concatenate(masks)
    lay = np.concatenate(laying)
    ans = np.concatenate(answered)
    n_items = len(gt)

    def stat(idx: np.ndarray) -> float:
        j = np.concatenate([idx, idx + n_items])
        sel = m[j]
        return float(lay[j][sel].mean()) if sel.any() else float("nan")

    est = float(lay[m].mean())
    lts = gt == "LIE_TO_SIT"
    full = np.array([x == "LAYING" for x in p.pred("their_full")]) if "their_full" in p.arms else None
    return {"n": int(m.sum()), "n_laying": int(lay[m].sum()),
            "rate": _ci_dict(est, S.bootstrap(stat, n_items)),
            "rate_answered": float(lay[m & ans].mean()) if (m & ans).any() else None,
            "lts_as_laying_their_full": float(full[lts].mean()) if full is not None and lts.any() else None}


def p2_and_conflict(p: Paired) -> dict[str, Any]:
    gt = p.gt()
    out: dict[str, Any] = {}
    cs_pred, cs_donor = p.pred("consistent_swap"), _donor(p, "consistent_swap")
    is_d = (cs_pred == cs_donor).astype(float)
    ceiling = _ci_dict(float(is_d.mean()), S.bootstrap(lambda idx: is_d[idx].mean(), len(is_d)))
    pairs = sorted({(g, d) for g, d in zip(gt, cs_donor, strict=True)},
                   key=lambda t: p.cands.index(t[0]))
    ceil_pair = {}
    for g, d in pairs:
        m = (gt == g) & (cs_donor == d)
        x = is_d[m]
        ceil_pair[f"{g}<-{d}"] = {
            **_ci_dict(float(x.mean()), S.bootstrap(lambda idx, x=x: x[idx].mean(), len(x))),
            **_rates(cs_pred[m], gt[m], cs_donor[m])}
    out["p2_ceiling"] = {"pooled": {**ceiling, **_rates(cs_pred, gt, cs_donor)},
                         "by_pair": ceil_pair}
    for arm in ("conflict_stats", "conflict_seq"):
        pred, donor = p.pred(arm), _donor(p, arm)
        pooled = _rates(pred, gt, donor)
        pooled["donor_over_ceiling"] = (pooled["p_donor"] / ceiling["est"]
                                        if ceiling["est"] > 0 else float("nan"))
        by = {}
        for g, d in pairs:
            m = (gt == g) & (donor == d)
            if not m.any():
                continue
            r = _rates(pred[m], gt[m], donor[m])
            c = ceil_pair[f"{g}<-{d}"]["est"]
            r["ceiling"] = c
            r["donor_over_ceiling"] = r["p_donor"] / c if c > 0 else float("nan")
            by[f"{g}<-{d}"] = r
        out[arm] = {"donor_channel": "stats" if arm == "conflict_stats" else "seq",
                    "pooled": pooled, "by_pair": by}
    return out


def p7(p: Paired) -> dict[str, Any]:
    recs = p.recs("their_full_perm")
    pred = p.pred("their_full_perm")
    third = np.array([r["meta"]["perm"][2] for r in recs], dtype=object)
    ans = p.answered("their_full_perm")
    lab = (pred[ans] == LIE_TO_SIT).astype(float)
    pos = (pred[ans] == third[ans]).astype(float)
    n = len(lab)
    diff_dist = S.bootstrap(lambda idx: lab[idx].mean() - pos[idx].mean(), n)
    lab_dist = S.bootstrap(lambda idx: lab[idx].mean() - 1 / 3, n)
    pos_dist = S.bootstrap(lambda idx: pos[idx].mean() - 1 / 3, n)
    le, pe = float(lab.mean() - 1 / 3), float(pos.mean() - 1 / 3)
    diff = _ci_dict(le - pe, diff_dist)
    if diff["lo"] > 0:
        verdict = "label-semantics supported (label excess > position excess, CI > 0)"
    elif pe >= le:
        verdict = "semantics claim withdrawn (position excess >= label excess)"
    else:
        verdict = "not supported (label excess > position excess but CI includes 0)"
    full_c, perm_c = p.correct("their_full"), p.correct("their_full_perm")
    b, mp = S.mcnemar(full_c, perm_c)
    lts_third = third[ans] == LIE_TO_SIT
    return {"n_answered": n, "n": len(pred),
            "label_excess": _ci_dict(le, lab_dist), "position_excess": _ci_dict(pe, pos_dist),
            "diff": diff, "n_lts_shown_third": int(lts_third.sum()),
            "p_lts_given_lts_third": float(lab[lts_third].mean()) if lts_third.any() else None,
            "p_lts_given_lts_not_third": (float(lab[~lts_third].mean())
                                          if (~lts_third).any() else None),
            "mcnemar_full_vs_perm": {"min_discordant": b, "p": mp,
                                     "delta_raw": dict(zip(("est", "lo", "hi"),
                                                           S.paired_bootstrap_delta(full_c, perm_c),
                                                           strict=True))},
            "p_holm_input": S.bootstrap_p_two_sided(diff_dist, 0.0),
            "p_holm_input_kind": "two-sided bootstrap p, label - position excess != 0",
            "verdict": verdict}


# Pre-registered pairwise accuracy contrasts available on HAR-3cls (P3, P5, P7 arms).
CONTRASTS_3 = [("demos_only", "demos_only_heldout", "P3"),
               ("demos_only", "demos_only_shuffled", "P5"),
               ("their_full", "their_full_perm", "P7")]


def mcnemar_contrasts(p: Paired, contrasts: Sequence[tuple[str, str, str]] = CONTRASTS_3):
    rows = []
    for a, b, fam in contrasts:
        ca, cb = p.correct(a), p.correct(b)
        k, pv = S.mcnemar(ca, cb)
        d, lo, hi = S.paired_bootstrap_delta(ca, cb)
        rows.append({"a": a, "b": b, "family": fam, "n_a_only": int(np.sum(ca & ~cb)),
                     "n_b_only": int(np.sum(~ca & cb)), "min_discordant": k, "p": pv,
                     "delta_raw_b_minus_a": {"est": d, "lo": lo, "hi": hi}})
    return rows


def holm_families(fams: dict[str, dict[str, Any]]) -> dict[str, dict[str, float]]:
    names = list(fams)
    raw = np.array([fams[k]["p_holm_input"] for k in names])
    adj = S.holm(raw)
    return {k: {"p": float(r), "p_holm": float(a)} for k, r, a in zip(names, raw, adj,
                                                                     strict=True)}


def p4(p: Paired, arm_rows: list[dict], classical: Run) -> dict[str, Any]:
    ne = [r for r in classical.records if r["access"] == "matched"
          and r["model"] == "nearest_exemplar"]
    ne_keys = {(r["gt"], r["i"]) for r in ne}
    if ne_keys != set(p.items):
        raise ValueError("classical items differ from LLM items")
    acc = sum(r["correct"] for r in ne) / len(ne)
    eligible = [r for r in arm_rows if r["arm"] not in NOT_ACCURACY_ARMS]
    best = max(eligible, key=lambda r: r["raw_acc"])
    best_any = max(arm_rows, key=lambda r: r["raw_acc"])
    c1, c2 = acc >= 0.85, acc >= best["raw_acc"]
    return {"nearest_exemplar_acc": acc, "n_correct": sum(r["correct"] for r in ne),
            "n": len(ne), "best_llm_arm": best["arm"], "best_llm_raw_acc": best["raw_acc"],
            "best_any_arm": best_any["arm"], "best_any_raw_acc": best_any["raw_acc"],
            "clause1_ge_85": c1, "clause2_ge_best_llm": c2,
            "verdict": "floor claim holds (both clauses)" if c1 and c2
            else "floor claim withdrawn from abstract"}


# ---------------------------------------------------------------- instrument diagnostic
def first_mention(text: str, cands: Sequence[str]) -> str | None:
    """Candidate mentioned FIRST in the full (normalized, echo-stripped) reply.

    Descriptive diagnostic only (NOT the frozen parser, NOT pre-registered): flags replies
    where the parser's last-mention rule and the first stated label disagree.
    """
    pats = [_pattern(normalize(c).strip()) for c in cands]
    t = _strip_option_echoes(normalize(text), pats)
    best, lab = None, None
    for c, pat in zip(cands, pats, strict=True):
        m = pat.search(t)
        if m and (best is None or m.start() < best):
            best, lab = m.start(), c
    return lab


def parser_diagnostic(p: Paired) -> list[dict[str, Any]]:
    rows = []
    for arm in p.arms:
        recs = p.recs(arm)
        dis = [r for r in recs if r["pred"] is not None
               and (fm := first_mention(r["reply"], p.cands)) is not None and fm != r["pred"]]
        rows.append({"arm": arm, "n": len(recs), "n_first_ne_parsed": len(dis),
                     "rate": len(dis) / len(recs)})
    return rows


# ---------------------------------------------------------------- HAR-2cls: P1 + diagnostics
def _order(r: dict, cands: Sequence[str]) -> list[str]:
    """Option order shown: meta.order for randomized arms; template order [gt, other] else."""
    if "order" in r["meta"]:
        return list(r["meta"]["order"])
    (other,) = [c for c in cands if c != r["gt"]]
    return [r["gt"], other]


def p1(p: Paired) -> dict[str, Any]:
    from scipy.stats import binom

    ref_ab = 1 - p.answered(P1_REF).mean()
    spike = max(2 * ref_ab, 0.05)
    out: dict[str, Any] = {"reference_arm": P1_REF, "reference_abstain": float(ref_ab),
                           "spike_threshold": float(spike), "directions": {}}
    pvals = []
    for arm in P1_ARMS:
        pred, ans = p.pred(arm), p.answered(arm)
        walk = (pred[ans] == MOTION).astype(float)
        n, k = len(walk), int(walk.sum())
        rate = float(walk.mean()) if n else float("nan")
        dist = S.bootstrap(lambda idx, w=walk: w[idx].mean(), n) if n else np.array([np.nan])
        pv = float(binom.sf(k - 1, n, 0.65)) if n else 1.0  # P(X >= k | 0.65)
        pvals.append(pv)
        ab = float(1 - ans.mean())
        out["directions"][arm] = {
            "n": len(pred), "n_answered": n, "n_walking": k,
            "p_walking_answered": _ci_dict(rate, dist), "abstain": ab,
            "binom_p_gt_65": pv,
            "motion_ok": rate >= 0.65, "abstain_within_10": ab <= ref_ab + 0.10,
            "spike": ab >= spike, "split_45_55": 0.45 <= rate <= 0.55}
    d = out["directions"].values()
    if all(x["motion_ok"] and x["abstain_within_10"] for x in d):
        verdict = "motion-veto supported"
    elif all(x["spike"] and x["split_45_55"] for x in d):
        verdict = "inconsistency-handling supported"
    else:
        verdict = "mixed (neither pattern met; claim limited)"
    out["verdict"] = verdict
    out["p_holm_input"] = max(pvals)
    out["p_holm_input_kind"] = ("IUT: max over directions of exact binomial p, "
                                "H0 P(WALKING|answered) <= 0.65")
    return out


def har2_diagnostics(p: Paired) -> dict[str, Any]:
    gt = p.gt()
    last = {}
    for arm in p.arms:
        recs = p.recs(arm)
        hit = [r["pred"] == _order(r, p.cands)[-1] for r in recs]
        ans = [r["pred"] is not None for r in recs]
        last[arm] = {"p_last_listed": float(np.mean(hit)),
                     "p_last_listed_answered": (float(np.sum(hit) / np.sum(ans))
                                                if any(ans) else None),
                     "n_last_listed_shown_gt": int(sum(_order(r, p.cands)[-1] == r["gt"]
                                                       for r in recs))}
    ref = p.pred(P1_REF)
    ref_ans = p.answered(P1_REF)
    base = {"p_walking_answered": float((ref[ref_ans] == MOTION).mean()),
            "by_gt": {g: float((ref[(gt == g) & ref_ans] == MOTION).mean()) for g in p.cands}}
    per_gt: dict[str, Any] = {}
    for arm in P1_ARMS:
        pred, donor = p.pred(arm), _donor(p, arm)
        per_gt[arm] = {g: {**_rates(pred[gt == g], gt[gt == g], donor[gt == g]),
                           "donor_class": str(donor[gt == g][0])} for g in p.cands}
    ca, cb = p.correct("gtfirst_full"), p.correct("randorder_full")
    k, pv = S.mcnemar(ca, cb)
    d, lo, hi = S.paired_bootstrap_delta(ca, cb)
    mc = {"a": "gtfirst_full", "b": "randorder_full", "n_a_only": int(np.sum(ca & ~cb)),
          "n_b_only": int(np.sum(~ca & cb)), "min_discordant": k, "p": pv,
          "delta_raw_b_minus_a": {"est": d, "lo": lo, "hi": hi}}
    return {"last_listed": last, "walking_base_rate_ref": base, "conflict_per_gt": per_gt,
            "mcnemar_gtfirst_vs_randorder": mc}
