"""LightGBM baseline + per-prediction explanations (top contributing features)."""
from __future__ import annotations

import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd


def train(X_tr, y_tr, X_va, y_va, params: dict) -> lgb.Booster:
    params = {"objective": "binary", "metric": "average_precision", "verbosity": -1, **params}
    rounds = params.pop("num_boost_round", 2000)
    pos_weight = (len(y_tr) - y_tr.sum()) / max(y_tr.sum(), 1)
    params.setdefault("scale_pos_weight", min(pos_weight, 50))
    dtr = lgb.Dataset(X_tr, y_tr)
    dva = lgb.Dataset(X_va, y_va, reference=dtr)
    return lgb.train(params, dtr, rounds, valid_sets=[dva],
                     callbacks=[lgb.early_stopping(100, verbose=False)])


def explain(model: lgb.Booster, X: pd.DataFrame, top_k: int = 3) -> list[list[tuple[str, float]]]:
    contrib = model.predict(X, pred_contrib=True)[:, :-1]  # last col = bias
    names = np.array(X.columns)
    idx = np.argsort(-contrib, axis=1)[:, :top_k]
    return [[(names[j], float(contrib[i, j])) for j in row] for i, row in enumerate(idx)]


def save(model: lgb.Booster, features: list[str], out_dir: str | Path, meta: dict) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_model(str(out_dir / "model.txt"))
    (out_dir / "meta.json").write_text(json.dumps({"features": features, **meta}, indent=2))


def load(model_dir: str | Path) -> tuple[lgb.Booster, dict]:
    model_dir = Path(model_dir)
    meta = json.loads((model_dir / "meta.json").read_text())
    return lgb.Booster(model_file=str(model_dir / "model.txt")), meta
