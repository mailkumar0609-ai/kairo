"""Prediction targets.

In the PhysioNet 2019 data, SepsisLabel turns 1 six hours BEFORE clinical
sepsis onset (t_sepsis). We recover t_sepsis = first positive hour + 6 and
build our own horizon labels:

    y_H(t) = 1  if  t < t_sepsis <= t + H

Hours at or after onset are dropped: once sepsis has happened, there is
nothing left to predict, and keeping them leaks the answer.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CHALLENGE_SHIFT = 6


def add_onset(df: pd.DataFrame) -> pd.DataFrame:
    first_pos = (
        df[df["SepsisLabel"] == 1].groupby("patient_id")["hour"].min()
        + CHALLENGE_SHIFT
    )
    df = df.copy()
    df["onset_hour"] = df["patient_id"].map(first_pos)  # NaN = never septic
    return df


def add_horizon_labels(df: pd.DataFrame, horizons: list[int]) -> pd.DataFrame:
    if "onset_hour" not in df:
        df = add_onset(df)
    df = df[~(df["hour"] >= df["onset_hour"])].copy()  # drop post-onset hours
    until = df["onset_hour"] - df["hour"]
    for h in horizons:
        df[f"y_{h}h"] = ((until > 0) & (until <= h)).astype(np.int8)
    df["hours_to_onset"] = until
    return df
