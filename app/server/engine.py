"""Turns a patient's charted observations into a risk score, NEWS2 and reasons.

Observations are bucketed into hours since admission (last value per hour),
then the exact same feature code used in training is applied.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from sentinel import model as M  # noqa: E402
from sentinel.data import ALL_COLS  # noqa: E402
from sentinel.features import build_features  # noqa: E402
from sentinel.scores import news2  # noqa: E402

READABLE = {
    "HR": "heart rate", "O2Sat": "SpO2", "Temp": "temperature", "SBP": "systolic BP", "MAP": "mean BP",
    "DBP": "diastolic BP", "Resp": "respiratory rate", "FiO2": "oxygen given", "WBC": "WBC count",
    "Lactate": "lactate", "Creatinine": "creatinine", "BUN": "urea (BUN)", "Platelets": "platelets",
    "Glucose": "glucose", "Hgb": "haemoglobin", "Hct": "haematocrit", "Potassium": "potassium",
    "Bilirubin_total": "bilirubin", "pH": "blood pH", "PaCO2": "PaCO2", "HCO3": "bicarbonate",
    "Chloride": "chloride", "shock_index": "shock index (HR/SBP)", "sirs": "SIRS criteria",
    "qsofa_partial": "qSOFA signs", "map_below_65": "MAP below 65", "spo2_fio2": "SpO2/FiO2 ratio",
    "bun_creat_ratio": "urea/creatinine ratio", "Age": "age",
}
SUFFIX = {"_last": "", "_mean_6h": " (6 h trend)", "_mean_12h": " (12 h trend)", "_mean_24h": " (24 h trend)",
          "_min_6h": " (6 h low)", "_min_24h": " (24 h low)", "_max_6h": " (6 h high)", "_max_24h": " (24 h high)",
          "_delta_6h": " (change over 6 h)", "_delta_prev": " (change since last test)", "_std_6h": " (variability)",
          "_count": " (how often measured)", "_hrs_since": " (time since last check)"}


def readable(feature: str) -> str:
    for suf, txt in SUFFIX.items():
        if feature.endswith(suf):
            base = feature[: -len(suf)]
            return READABLE.get(base, base) + txt
    return READABLE.get(feature, feature)


COMPOSITE = {"shock_index": {"HR", "SBP"}, "sirs": {"HR", "Resp", "Temp"}, "map_below_65": {"MAP"},
             "spo2_fio2": {"O2Sat", "FiO2"}, "bun_creat_ratio": {"BUN", "Creatinine"}, "qsofa_partial": {"Resp", "SBP"},
             "Age": set()}


def _uses_measured(feature: str, measured: set) -> bool:
    """Only explain with variables actually charted for this patient."""
    if feature in COMPOSITE:
        return COMPOSITE[feature] <= measured
    base = feature
    for suf in SUFFIX:
        if feature.endswith(suf):
            base = feature[: -len(suf)]
            break
    return base in measured


class Engine:
    def __init__(self) -> None:
        self.model = self.meta = None
        for d in (os.environ.get("KAIRO_MODEL_DIR"), str(Path(__file__).resolve().parents[1] / "model"),
                  "models/lgbm_sparse_4h", "models/lgbm_baseline"):
            if d and (Path(d) / "model.txt").exists():
                self.model, self.meta = M.load_lite(d)
                self.model_dir = d
                break

    sensitivity = "standard"

    @property
    def levels(self) -> dict:
        return (self.meta or {}).get("sensitivity", {})

    @property
    def threshold(self) -> float | None:
        if not self.meta:
            return None
        lvl = self.levels.get(self.sensitivity)
        return lvl["threshold"] if lvl else self.meta["threshold"]

    def score(self, obs: list[dict], admitted_at: str, age: float, gender: int, unit: str) -> dict:
        """obs: [{ts, var, value}] -> {risk, news2, reasons, hours}"""
        t0 = datetime.fromisoformat(admitted_at)
        df = pd.DataFrame(obs) if obs else pd.DataFrame(columns=["ts", "var", "value"])
        if len(df):
            df["hour"] = [max(0, int((datetime.fromisoformat(t) - t0).total_seconds() // 3600)) for t in df.ts]
            wide = df.sort_values("ts").pivot_table(index="hour", columns="var", values="value", aggfunc="last")
        else:
            wide = pd.DataFrame(index=[0])
        hours = int(wide.index.max()) + 1 if len(wide) else 1
        raw = pd.DataFrame(index=range(hours), columns=ALL_COLS, dtype=float)
        for c in wide.columns:
            if c in raw.columns:
                raw.loc[wide.index, c] = wide[c].to_numpy()
        raw = raw.assign(Age=age, Gender=gender, Unit1=float(unit == "medical"), Unit2=float(unit == "surgical"),
                         HospAdmTime=0.0, ICULOS=np.arange(1, hours + 1), SepsisLabel=0)
        raw.insert(0, "patient_id", "live")
        raw.insert(1, "hospital", "live")
        raw.insert(2, "hour", range(hours))
        feat = build_features(raw).tail(1)
        measured = set(df["var"]) if len(df) else set()
        vitals = {"HR", "SBP", "DBP", "MAP", "Resp", "O2Sat", "Temp"}
        n_sets = int(df[df["var"].isin(vitals)]["hour"].nunique()) if len(df) else 0
        out = {"news2": int(news2(feat)[0]), "risk": None, "reasons": [], "hours": hours, "n_sets": n_sets}
        if self.model is not None:
            X = feat[self.meta["features"]]
            out["risk"] = float(self.model.predict(X, num_iteration=self.model.best_iteration)[0])
            # show physiological drivers only: charting-frequency features are not actionable at the bedside
            top = M.explain(self.model, X, top_k=25)[0]
            out["reasons"] = [readable(n) for n, v in top
                              if v > 0 and not n.endswith(("_count", "_hrs_since")) and _uses_measured(n, measured)][:3]
        return out
