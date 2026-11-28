"""Dependency-free LightGBM inference (numpy only).

Reads a LightGBM text model and reproduces Booster.predict for numerical splits,
so the app runs without the lightgbm/scipy binaries (smaller, works on hosts
without libgomp). Training still uses real LightGBM.

`predict(X, pred_contrib=True)` returns per-feature contributions computed with
the Saabas path method (change in node value along the decision path). The bias
column (last) plus all contributions equals the raw score exactly; the ranking of
features is used only to pick the top reasons shown to staff.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

_ZERO = 1e-35


class _Tree:
    def __init__(self, kv: dict[str, str]):
        n_leaves = int(kv["num_leaves"])
        f = lambda k, t=float: np.array(kv[k].split(), dtype=t) if k in kv else np.array([], dtype=t)  # noqa: E731
        self.leaf_value = f("leaf_value")
        self.shrinkage = float(kv.get("shrinkage", 1))
        if n_leaves == 1:
            self.single = True
            return
        self.single = False
        if int(kv.get("num_cat", 0)):
            raise ValueError("categorical splits are not supported by lgbm_lite")
        self.feature = f("split_feature", int)
        self.threshold = f("threshold")
        self.decision = f("decision_type", int)
        self.left = f("left_child", int)
        self.right = f("right_child", int)
        self.internal_value = f("internal_value")

    def _child(self, node: int, x: np.ndarray) -> int:
        dt = self.decision[node]
        missing = (dt >> 2) & 3            # 0 none, 1 zero, 2 nan
        default_left = bool(dt & 2)
        v = x[self.feature[node]]
        if missing != 2 and math.isnan(v):
            v = 0.0
        if (missing == 1 and abs(v) <= _ZERO) or (missing == 2 and math.isnan(v)):
            return self.left[node] if default_left else self.right[node]
        return self.left[node] if v <= self.threshold[node] else self.right[node]

    def value(self, x: np.ndarray) -> float:
        if self.single:
            return float(self.leaf_value[0])
        node = 0
        while node >= 0:
            node = self._child(node, x)
        return float(self.leaf_value[~node])

    def contrib(self, x: np.ndarray, out: np.ndarray) -> None:
        if self.single:
            out[-1] += self.leaf_value[0]
            return
        node = 0
        out[-1] += self.internal_value[0]
        while node >= 0:
            nxt = self._child(node, x)
            child_val = self.leaf_value[~nxt] if nxt < 0 else self.internal_value[nxt]
            out[self.feature[node]] += child_val - self.internal_value[node]
            node = nxt


class LiteBooster:
    def __init__(self, model_file: str | Path):
        text = Path(model_file).read_text()
        header, *blocks = text.split("\nTree=")
        head = dict(line.split("=", 1) for line in header.splitlines() if "=" in line)
        self.feature_names = head["feature_names"].split()
        obj = head.get("objective", "")
        self.sigmoid = float(obj.split("sigmoid:")[1].split()[0]) if "sigmoid:" in obj else None
        self.trees = []
        for b in blocks:
            body = b.split("\nend of trees")[0]
            kv = dict(line.split("=", 1) for line in body.splitlines()[1:] if "=" in line)
            if "num_leaves" in kv:
                self.trees.append(_Tree(kv))
        self.best_iteration = len(self.trees)

    def _matrix(self, X) -> np.ndarray:
        if hasattr(X, "columns"):
            X = X[self.feature_names]
        return np.asarray(X, dtype=float)

    def predict(self, X, num_iteration: int | None = None, pred_contrib: bool = False) -> np.ndarray:
        M = self._matrix(X)
        trees = self.trees[: num_iteration] if num_iteration and num_iteration > 0 else self.trees
        if pred_contrib:
            out = np.zeros((len(M), M.shape[1] + 1))
            for i, x in enumerate(M):
                for t in trees:
                    t.contrib(x, out[i])
            return out
        raw = np.array([sum(t.value(x) for t in trees) for x in M])
        return 1 / (1 + np.exp(-self.sigmoid * raw)) if self.sigmoid else raw
