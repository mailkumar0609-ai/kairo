"""Bedside early-warning scores that clinicians already use, for comparison.

NEWS2 (Royal College of Physicians, 2017), SpO2 scale 1. Consciousness (ACVPU)
is not available in the data and is scored 0. qSOFA is partial: GCS is missing,
so it uses only respiratory rate >= 22 and systolic BP <= 100 (max 2).
Missing values score 0, as a nurse would not score an unmeasured sign.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _band(x: pd.Series, edges: list[float], points: list[int]) -> np.ndarray:
    """points[i] applies when x <= edges[i]; the last entry applies above all edges."""
    out = np.full(len(x), points[-1], dtype=np.int8)
    v = x.to_numpy()
    for e, p in reversed(list(zip(edges, points[:-1]))):
        out[v <= e] = p
    out[np.isnan(v)] = 0
    return out


def news2(df: pd.DataFrame) -> np.ndarray:
    s = np.zeros(len(df), dtype=np.int8)
    s += _band(df["Resp_last"], [8, 11, 20, 24], [3, 1, 0, 2, 3])
    s += _band(df["O2Sat_last"], [91, 93, 95], [3, 2, 1, 0])
    s += np.where(df["FiO2_last"].to_numpy() > 0.21, 2, 0).astype(np.int8)
    s += _band(df["SBP_last"], [90, 100, 110, 219], [3, 2, 1, 0, 3])
    s += _band(df["HR_last"], [40, 50, 90, 110, 130], [3, 1, 0, 1, 2, 3])
    s += _band(df["Temp_last"], [35.0, 36.0, 38.0, 39.0], [3, 1, 0, 1, 2])
    return s


def qsofa_partial(df: pd.DataFrame) -> np.ndarray:
    return ((df["Resp_last"] >= 22).astype(np.int8) + (df["SBP_last"] <= 100).astype(np.int8)).to_numpy()
