"""Non-LLM reference baselines on the same evaluation items (P4). CPU only.

Features: the 12 summary statistics the prompt shows — mean and variance of acc X/Y/Z and
gyro X/Y/Z — each rounded to 3 decimals exactly as the vendored template prints them
(``np.around(..., 3)``), so the classical models see the same numbers the LLM sees.

Matched access (per 3-cls item ``(gt, i)``): the training set is EXACTLY the
``demos_theirs`` segments of that prompt (one per candidate class); features are z-scored
with the mean/std of those demo segments only (zero std -> 1), then the test item is
classified by nearest centroid and by 1-NN (Euclidean). With one demo per class the
centroid IS the demo, so the two coincide by construction; both are reported as specified.

Full access (context only): logistic regression and random forest on all segments of the
candidate classes, subject-held-out ``GroupKFold`` (groups = user), standardized inside
the pipeline; accuracy reported over all segments and over the evaluation items.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

from sensorllm.data.hapt import LABEL2ID, Segment
from sensorllm.demos import demos_theirs

Data = Mapping[int, Sequence[Segment]]

N_FOLDS = 5
RF_SEED = 0
RF_TREES = 500


def features(seg: Segment) -> np.ndarray:
    """12 prompt-visible stats: [mean, var] for acc X,Y,Z then gyro X,Y,Z (rounded to 3)."""
    out = []
    for arr in (seg.acc, seg.gyr):
        for k in range(3):
            col = arr[:, k]
            out += [np.around(col.mean(), 3), np.around(col.var(), 3)]
    return np.asarray(out, dtype=float)


def _zscore(train: np.ndarray, test: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mu, sd = train.mean(axis=0), train.std(axis=0)
    sd = np.where(sd == 0, 1.0, sd)
    return (train - mu) / sd, (test - mu) / sd


def matched_access(data: Data, gt: str, i: int, cands: Sequence[str]) -> dict[str, str]:
    """Nearest-centroid and 1-NN predictions for item ``data[gt][i]`` from its demos only."""
    demos = demos_theirs(data, gt, i, cands)
    labels = list(demos)
    y = np.asarray(labels)
    xtr = np.stack([features(demos[c]) for c in labels])
    xte = features(data[LABEL2ID[gt]][i])[None, :]
    ztr, zte = _zscore(xtr, xte)
    centroids = {c: ztr[y == c].mean(axis=0) for c in labels}
    nc = min(labels, key=lambda c: float(np.linalg.norm(zte[0] - centroids[c])))
    nn = labels[int(np.argmin(np.linalg.norm(ztr - zte, axis=1)))]
    return {"nearest_centroid": nc, "one_nn": nn}


def full_access(data: Data, cands: Sequence[str]) -> dict[str, list[tuple[str, int, str]]]:
    """Subject-held-out CV predictions: {model: [(class, index_in_class, pred), ...]}."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold, cross_val_predict
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    rows = [(c, j, s) for c in cands for j, s in enumerate(data[LABEL2ID[c]])]
    x = np.stack([features(s) for _, _, s in rows])
    y = np.asarray([c for c, _, _ in rows])
    groups = np.asarray([s.user for _, _, s in rows])
    models = {
        "logreg": make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000)),
        "random_forest": make_pipeline(
            StandardScaler(), RandomForestClassifier(n_estimators=RF_TREES, random_state=RF_SEED)
        ),
    }
    cv = GroupKFold(n_splits=N_FOLDS)
    out = {}
    for name, model in models.items():
        pred = cross_val_predict(model, x, y, groups=groups, cv=cv)
        out[name] = [(c, j, str(p)) for (c, j, _), p in zip(rows, pred, strict=True)]
    return out
