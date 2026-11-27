"""Clinically meaningful metrics, not just AUROC.

Alarm evaluation mimics a real bedside system:
  - threshold chosen for a fixed alarm budget (alarms per patient-day)
  - after an alarm, the same patient is snoozed for `snooze` hours
  - a septic patient counts as "warned" only if an alarm fires within
    `window` hours before onset (earlier alarms are not credited)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score


def threshold_for_budget(p: np.ndarray, alarms_per_day: float) -> float:
    """Threshold so that ~`alarms_per_day` hours per 24 exceed it (before snooze)."""
    return float(np.quantile(p, 1 - alarms_per_day / 24))


def threshold_for_alarm_rate(df: pd.DataFrame, alarms_per_day: float, p_col: str = "risk",
                             snooze: int = 6, iters: int = 18) -> float:
    """Bisection on threshold so ACTUAL alarms (after snooze) match the budget."""
    lo, hi = 0.0, 1.0
    for _ in range(iters):
        mid = (lo + hi) / 2
        rate = alarm_metrics(df, mid, p_col, snooze=snooze)["alarms_per_patient_day"]
        lo, hi = (mid, hi) if rate > alarms_per_day else (lo, mid)
    return hi


def alarm_metrics(df: pd.DataFrame, thr: float, p_col: str = "risk",
                  window: int = 12, snooze: int = 6) -> dict:
    """Vectorised: only rows above threshold are visited in Python."""
    df = df.sort_values(["patient_id", "hour"])
    pid = pd.factorize(df["patient_id"])[0]
    hours, risk = df["hour"].to_numpy(), df[p_col].to_numpy()
    tto = df["hours_to_onset"].to_numpy()
    n_pat = pid.max() + 1
    fired = np.zeros(len(df), dtype=bool)
    last_p, next_ok = -1, -np.inf
    for i in np.flatnonzero(risk >= thr):
        if pid[i] != last_p:
            last_p, next_ok = pid[i], -np.inf
        if hours[i] >= next_ok:
            fired[i] = True
            next_ok = hours[i] + snooze
    septic = np.zeros(n_pat, dtype=bool)
    septic[pid[~np.isnan(tto)]] = True
    any_alarm = np.bincount(pid, weights=fired, minlength=n_pat) > 0
    hit = fired & (tto > 0) & (tto <= window)
    warned = np.bincount(pid, weights=hit, minlength=n_pat) > 0
    lead = pd.Series(tto[hit]).groupby(pid[hit]).max()
    n_sep, n_non, n_alarms = int(septic.sum()), int((~septic).sum()), int(fired.sum())
    return {
        "threshold": float(thr),
        "alarms_per_patient_day": n_alarms / (len(df) / 24),
        "septic_warned_in_window": float(warned.sum() / n_sep) if n_sep else None,
        "median_lead_time_h": float(lead.median()) if len(lead) else None,
        "nonseptic_patients_with_any_alarm": float(any_alarm[~septic].sum() / n_non) if n_non else None,
        "ppv_per_alarm": None if n_alarms == 0 else float(warned.sum() / n_alarms),
    }


def evaluate(df: pd.DataFrame, y_col: str, thresholds: dict[str, float],
             p_col: str = "risk", window: int = 12, snooze: int = 6) -> dict:
    y, p = df[y_col].to_numpy(), df[p_col].to_numpy()
    res = {"n_hours": int(len(y)), "n_patients": int(df["patient_id"].nunique()),
           "septic_patients": int(df.loc[df["hours_to_onset"].notna(), "patient_id"].nunique()),
           "prevalence": float(y.mean())}
    if 0 < y.sum() < len(y):
        res["auroc"] = float(roc_auc_score(y, p))
        res["auprc"] = float(average_precision_score(y, p))
    res["brier"] = float(brier_score_loss(y, p))
    res["operating_points"] = {name: alarm_metrics(df, thr, p_col, window, snooze)
                               for name, thr in thresholds.items()}
    return res


def calibration_table(y: np.ndarray, p: np.ndarray, bins: int = 10) -> pd.DataFrame:
    frac, mean = calibration_curve(y, p, n_bins=bins, strategy="quantile")
    return pd.DataFrame({"mean_predicted": mean, "observed_rate": frac})
