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


def _snoozed_alarms(hours: np.ndarray, risk: np.ndarray, thr: float, snooze: int) -> np.ndarray:
    fired = np.zeros(len(risk), dtype=bool)
    next_allowed = -np.inf
    for i in np.flatnonzero(risk >= thr):
        if hours[i] >= next_allowed:
            fired[i] = True
            next_allowed = hours[i] + snooze
    return fired


def alarm_metrics(df: pd.DataFrame, thr: float, p_col: str = "risk",
                  window: int = 12, snooze: int = 6) -> dict:
    df = df.sort_values(["patient_id", "hour"])
    n_alarms, warned, lead, false_pts, n_sep, n_non = 0, 0, [], 0, 0, 0
    for _, g in df.groupby("patient_id", sort=False):
        fired = _snoozed_alarms(g["hour"].to_numpy(), g[p_col].to_numpy(), thr, snooze)
        n_alarms += int(fired.sum())
        tto = g["hours_to_onset"].to_numpy()
        if np.isnan(tto[0]):
            n_non += 1
            false_pts += bool(fired.any())
        else:
            n_sep += 1
            hit = fired & (tto > 0) & (tto <= window)
            if hit.any():
                warned += 1
                lead.append(float(tto[hit].max()))
    return {
        "threshold": thr,
        "alarms_per_patient_day": n_alarms / (len(df) / 24),
        "septic_warned_in_window": warned / n_sep if n_sep else None,
        "median_lead_time_h": float(np.median(lead)) if lead else None,
        "nonseptic_patients_with_any_alarm": false_pts / n_non if n_non else None,
        "ppv_per_alarm": None if n_alarms == 0 else warned / n_alarms,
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
