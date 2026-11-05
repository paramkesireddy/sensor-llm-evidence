"""Parser calibration against two independent human labelers (CSV worksheets A and B).

Inputs: calibration/worksheet_A.csv, worksheet_B.csv (item_id, task, candidate_labels,
reply_text, human_label), calibration/key_75.jsonl (item_id -> source + job key), and the
frozen parser's stored ``pred`` for each job, read from the run's results.jsonl (None ->
``ABSTAIN``). The CSVs were exported blind (no parser output, gt, arm or run).

``validate`` refuses (ValueError) unless both files have exactly the key's items, every
non-label cell matches the other file, and every label is one of the row's candidate_labels.

``analyse`` reports, all descriptive:
- ``sample60``: Cohen's kappa A-B, A-parser, B-parser (label set pooled over both tasks:
  the two tasks' labels are disjoint apart from ABSTAIN), with raw agreement counts and a
  percentile item-bootstrap 95% CI (sensorllm.stats conventions); parser accuracy against
  the human consensus on items where A == B; the A != B items are counted and listed, never
  adjudicated;
- ``census``: the abstention census (every parser abstention in one run): how many each
  labeler, and both, also label ABSTAIN; parser accuracy against consensus where A == B;
- ``all75``: kappa A-B over all items.

``analyse_extension`` (prereg/AMENDMENTS.md A4(c)) scores the 45-reply extension: per model,
on items where A == B, how often the frozen parser and S2 (``sensorllm.parsing.parse_s2``)
match the consensus, the discordant counts (S2-only / parser-only correct), their exact
McNemar p, and the registered gate ``s2_validated`` = (S2 matches >= parser matches); plus
per-stratum (divergent / non-divergent) counts, kappa A-B, the labeler disagreements (not
adjudicated) and the consensus items both scorers miss. Filled files must match the blank in
every non-label cell.
"""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from sensorllm import stats as S

ABSTAIN = "ABSTAIN"


def read_csv(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(path.read_bytes().decode("utf-8-sig"), newline="")))


def kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(a) | set(b)) / n**2
    return float("nan") if pe == 1 else (po - pe) / (1 - pe)


def validate(rows_a: list[dict], rows_b: list[dict], key_ids: list[str]) -> None:
    errs = []
    for name, rows in (("A", rows_a), ("B", rows_b)):
        if sorted(r["item_id"] for r in rows) != sorted(key_ids):
            errs.append(f"{name}: item_ids differ from the key")
        for r in rows:
            if r["human_label"] not in r["candidate_labels"].split(" / "):
                errs.append(f"{name} {r['item_id']}: invalid label {r['human_label']!r}")
    fb = {r["item_id"]: r for r in rows_b}
    for r in rows_a:
        o = fb.get(r["item_id"])
        if o and any(r[c] != o[c] for c in ("task", "candidate_labels", "reply_text")):
            errs.append(f"{r['item_id']}: non-label cells differ between A and B")
    if errs:
        raise ValueError("; ".join(errs))


def _kappa_ci(a: list[str], b: list[str]) -> dict[str, Any]:
    est = kappa(a, b)
    A, B = np.array(a), np.array(b)
    dist = S.bootstrap(lambda idx: kappa(list(A[idx]), list(B[idx])), len(a))
    lo, hi = S.percentile_ci(dist[~np.isnan(dist)])
    return {"est": est, "lo": lo, "hi": hi, "n": len(a),
            "n_agree": int(sum(x == y for x, y in zip(a, b, strict=True)))}


def _consensus(a: list[str], b: list[str], p: list[str]) -> dict[str, Any]:
    agree = [j for j in range(len(a)) if a[j] == b[j]]
    ok = sum(p[j] == a[j] for j in agree)
    return {"n": len(a), "n_consensus": len(agree), "n_labeler_disagree": len(a) - len(agree),
            "n_parser_matches_consensus": ok,
            "parser_acc_vs_consensus": ok / len(agree) if agree else None}


def analyse(rows_a: list[dict], rows_b: list[dict], key: list[dict],
            parser_pred: dict[str, str | None]) -> dict[str, Any]:
    validate(rows_a, rows_b, [k["id"] for k in key])
    la = {r["item_id"]: r["human_label"] for r in rows_a}
    lb = {r["item_id"]: r["human_label"] for r in rows_b}
    pp = {i: (v if v is not None else ABSTAIN) for i, v in parser_pred.items()}
    src = {k["id"]: k["source"] for k in key}
    out: dict[str, Any] = {}

    s60 = [k["id"] for k in key if src[k["id"]] == "sample_60"]
    a, b, p = [la[i] for i in s60], [lb[i] for i in s60], [pp[i] for i in s60]
    out["sample60"] = {"kappa_A_B": _kappa_ci(a, b), "kappa_A_parser": _kappa_ci(a, p),
                       "kappa_B_parser": _kappa_ci(b, p), **_consensus(a, b, p),
                       "disagreements": [{"item_id": i, "A": la[i], "B": lb[i]}
                                         for i in s60 if la[i] != lb[i]]}

    cen = [k["id"] for k in key if src[k["id"]] == "abstention_census"]
    if any(pp[i] != ABSTAIN for i in cen):
        raise ValueError("census item whose parser pred is not an abstention")
    a, b, p = [la[i] for i in cen], [lb[i] for i in cen], [pp[i] for i in cen]
    out["census"] = {"n_A_abstain": a.count(ABSTAIN), "n_B_abstain": b.count(ABSTAIN),
                     "n_both_abstain": sum(x == y == ABSTAIN for x, y in zip(a, b, strict=True)),
                     **_consensus(a, b, p),
                     "disagreements": [{"item_id": i, "A": la[i], "B": lb[i]}
                                       for i in cen if la[i] != lb[i]],
                     "consensus_non_abstain": [{"item_id": i, "label": la[i]} for i in cen
                                               if la[i] == lb[i] != ABSTAIN]}

    ids = [k["id"] for k in key]
    out["all75"] = {"kappa_A_B": _kappa_ci([la[i] for i in ids], [lb[i] for i in ids])}
    return out


def load_parser_preds(key: list[dict], runs_root: Path) -> dict[str, str | None]:
    """Frozen-parser ``pred`` for each key item, read from the run's own results.jsonl."""
    cache: dict[str, dict] = {}
    out = {}
    for k in key:
        if k["run"] not in cache:
            recs = map(json.loads, (runs_root / k["run"] / "results.jsonl").read_text().splitlines())
            cache[k["run"]] = {(r["arm"], r["gt"], int(r["i"])): r for r in recs}
        out[k["id"]] = cache[k["run"]][(k["arm"], k["gt"], int(k["i"]))]["pred"]
    return out


def analyse_extension(rows_a: list[dict], rows_b: list[dict], blank: list[dict], key: list[dict],
                      parser_pred: dict[str, str | None], s2_pred: dict[str, str | None]
                      ) -> dict[str, Any]:
    """A4(c) gate on the extension sample (see module docstring)."""
    validate(rows_a, rows_b, [k["id"] for k in key])
    fb = {r["item_id"]: r for r in blank}
    for name, rows in (("A", rows_a), ("B", rows_b)):
        for r in rows:
            if any(r[c] != fb[r["item_id"]][c]
                   for c in ("item_id", "task", "candidate_labels", "reply_text")):
                raise ValueError(f"{name} {r['item_id']}: non-label cells differ from the blank")
    la = {r["item_id"]: r["human_label"] for r in rows_a}
    lb = {r["item_id"]: r["human_label"] for r in rows_b}

    def ab(x: str | None) -> str:
        return ABSTAIN if x is None else x

    gate: dict[str, Any] = {}
    for model in dict.fromkeys(k["model"] for k in key):
        ids = [k["id"] for k in key if k["model"] == model]
        cons = [i for i in ids if la[i] == lb[i]]
        pm = np.array([ab(parser_pred[i]) == la[i] for i in cons])
        sm = np.array([ab(s2_pred[i]) == la[i] for i in cons])
        strata = {}
        for st in ("divergent", "non_divergent"):
            sids = [i for i in cons if next(k for k in key if k["id"] == i)["stratum"] == st]
            strata[st] = {"n_consensus": len(sids),
                          "n_parser_match": sum(ab(parser_pred[i]) == la[i] for i in sids),
                          "n_s2_match": sum(ab(s2_pred[i]) == la[i] for i in sids)}
        gate[model] = {"n": len(ids), "n_consensus": len(cons), "n_parser_match": int(pm.sum()),
                       "n_s2_match": int(sm.sum()), "n_s2_only": int(np.sum(sm & ~pm)),
                       "n_parser_only": int(np.sum(pm & ~sm)),
                       "mcnemar_p": S.mcnemar(sm, pm)[1] if len(cons) else None,
                       "s2_validated": int(sm.sum() >= pm.sum()), "by_stratum": strata}
    ids = [k["id"] for k in key]
    return {"kappa_A_B": _kappa_ci([la[i] for i in ids], [lb[i] for i in ids]), "gate": gate,
            "disagreements": [{"item_id": i, "A": la[i], "B": lb[i]} for i in ids if la[i] != lb[i]],
            "both_scorers_wrong": [
                {"item_id": i, "label": la[i], "parser": ab(parser_pred[i]), "s2": ab(s2_pred[i])}
                for i in ids if la[i] == lb[i] and ab(parser_pred[i]) != la[i]
                and ab(s2_pred[i]) != la[i]]}
