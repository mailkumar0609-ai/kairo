"""Hourly features, computed causally (only past and current data per hour).

For each variable:
  - last observed value (forward filled inside the stay)
  - missing indicator and hours since last measurement
  - rolling mean/min/max over windows, and a delta vs N hours ago (vitals)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import LABS, STATIC, VITALS


def build_features(df: pd.DataFrame, windows: list[int] = (6, 24)) -> pd.DataFrame:
    df = df.sort_values(["patient_id", "hour"]).reset_index(drop=True)
    g = df.groupby("patient_id", sort=False)
    out = {"patient_id": df["patient_id"], "hospital": df["hospital"], "hour": df["hour"]}

    for col in VITALS + LABS:
        observed = df[col].notna()
        # hours since last measurement
        last_obs_hour = df["hour"].where(observed)
        last_obs_hour = last_obs_hour.groupby(df["patient_id"]).ffill()
        out[f"{col}_hrs_since"] = (df["hour"] - last_obs_hour).fillna(999).astype(np.float32)
        out[f"{col}_last"] = g[col].ffill().astype(np.float32)
        out[f"{col}_count"] = observed.groupby(df["patient_id"]).cumsum().astype(np.float32)

    for col in VITALS:
        for w in windows:
            roll = g[col].rolling(w, min_periods=1)
            out[f"{col}_mean_{w}h"] = roll.mean().reset_index(level=0, drop=True).astype(np.float32)
            out[f"{col}_min_{w}h"] = roll.min().reset_index(level=0, drop=True).astype(np.float32)
            out[f"{col}_max_{w}h"] = roll.max().reset_index(level=0, drop=True).astype(np.float32)
        last = pd.Series(out[f"{col}_last"])
        out[f"{col}_delta_6h"] = (last - last.groupby(df["patient_id"]).shift(6)).astype(np.float32)

    for col in VITALS:  # variability + a longer window
        roll = g[col].rolling(6, min_periods=2)
        out[f"{col}_std_6h"] = roll.std().reset_index(level=0, drop=True).astype(np.float32)
        roll = g[col].rolling(12, min_periods=1)
        out[f"{col}_mean_12h"] = roll.mean().reset_index(level=0, drop=True).astype(np.float32)

    for col in LABS:  # lab trend: change between the last two measurements
        obs = df.loc[df[col].notna(), ["patient_id", col]]
        prev = pd.Series(np.nan, index=df.index)
        prev.loc[obs.index] = obs.groupby("patient_id")[col].shift(1).to_numpy()
        prev = prev.groupby(df["patient_id"]).ffill()
        out[f"{col}_delta_prev"] = (pd.Series(out[f"{col}_last"]) - prev).astype(np.float32)

    # clinical composites
    s = lambda k: pd.Series(out[k])  # noqa: E731
    hr, sbp = s("HR_last"), s("SBP_last")
    out["shock_index"] = (hr / sbp.replace(0, np.nan)).astype(np.float32)
    out["qsofa_partial"] = ((s("Resp_last") >= 22).astype(int) + (sbp <= 100).astype(int)).astype(np.float32)
    temp, wbc = s("Temp_last"), s("WBC_last")
    out["sirs"] = ((hr > 90).astype(int) + (s("Resp_last") > 20).astype(int)
                   + ((temp > 38) | (temp < 36)).astype(int)
                   + ((wbc > 12) | (wbc < 4)).astype(int)).astype(np.float32)
    out["map_below_65"] = (s("MAP_last") < 65).astype(np.float32)
    out["bun_creat_ratio"] = (s("BUN_last") / s("Creatinine_last").replace(0, np.nan)).astype(np.float32)
    out["spo2_fio2"] = (s("O2Sat_last") / s("FiO2_last").replace(0, np.nan)).astype(np.float32)

    for col in STATIC:
        out[col] = g[col].ffill().astype(np.float32)
    out["ICULOS"] = df["ICULOS"].astype(np.float32)

    return pd.DataFrame(out)


def feature_columns(feat: pd.DataFrame) -> list[str]:
    return [c for c in feat.columns if c not in ("patient_id", "hospital", "hour")]
