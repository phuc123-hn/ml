"""Confusion-matrix metrics and group bootstrap intervals (groups, not rows, are resampled)."""
from __future__ import annotations

import numpy as np

LABELS = ("normal", "sqli", "xss")
_IDX = {l: i for i, l in enumerate(LABELS)}


def _codes(y):
    return np.array([_IDX[v] for v in y], dtype=np.int64)


def confusion(y_true, y_pred) -> np.ndarray:
    k = len(LABELS)
    return np.bincount(_codes(y_true) * k + _codes(y_pred), minlength=k * k).reshape(k, k)


def summary(cm: np.ndarray) -> dict:
    """macro_f1 is the mean over classes that have true support in the slice."""
    cm = cm.astype(float)
    tp = np.diag(cm)
    sup, pred = cm.sum(1), cm.sum(0)
    with np.errstate(divide="ignore", invalid="ignore"):
        prec = np.where(pred > 0, tp / pred, 0.0)
        rec = np.where(sup > 0, tp / sup, np.nan)
        f1 = np.where(prec + np.nan_to_num(rec) > 0, 2 * prec * np.nan_to_num(rec) / (prec + np.nan_to_num(rec)), 0.0)
    out = {"macro_f1": float(f1[sup > 0].mean()) if (sup > 0).any() else float("nan"),
           "fpr_normal": float(cm[0, 1:].sum() / sup[0]) if sup[0] > 0 else float("nan")}
    for l, i in _IDX.items():
        out[f"recall_{l}"] = float(rec[i]) if sup[i] > 0 else float("nan")
        out[f"precision_{l}"] = float(prec[i]) if pred[i] > 0 else float("nan")
        out[f"support_{l}"] = int(sup[i])
    return out


def group_bootstrap(groups, y_true, y_pred, names, B: int, seed: int):
    """95% percentile interval per metric, resampling whole groups with replacement."""
    k = len(LABELS)
    _, inv = np.unique(np.asarray(groups, dtype=object).astype(str), return_inverse=True)
    g = int(inv.max()) + 1
    counts = np.bincount(inv * k * k + _codes(y_true) * k + _codes(y_pred), minlength=g * k * k).reshape(g, k * k)
    rng = np.random.default_rng(seed)
    draws = {n: [] for n in names}
    for _ in range(B):
        w = np.bincount(rng.integers(0, g, g), minlength=g)
        s = summary((w @ counts).reshape(k, k))
        for n in names:
            draws[n].append(s[n])
    ci = {}
    for n, v in draws.items():
        v = np.array(v, dtype=float)
        ci[n] = (float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5))) if np.isfinite(v).any() else (float("nan"),) * 2
    return ci, g
