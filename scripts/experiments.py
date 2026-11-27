"""Compare model variants on cached features.

Selection uses the INTERNAL test set only; external hospital B is reported for
information but must not drive choices (otherwise it stops being external).

    python scripts/experiments.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sentinel import model as M  # noqa: E402
from sentinel.evaluate import alarm_metrics, threshold_for_alarm_rate  # noqa: E402
from sklearn.metrics import average_precision_score, roc_auc_score  # noqa: E402
from train_baseline import split_patients  # noqa: E402

feat = pd.read_parquet("data/processed/features.parquet")
LABELS = [c for c in feat.columns if c.startswith("y_")] + ["hours_to_onset"]
ALL = [c for c in feat.columns if c not in ("patient_id", "hospital", "hour", *LABELS)]
SITE = {"HospAdmTime", "Unit1", "Unit2", "ICULOS"}
PATTERN = {c for c in ALL if c.endswith(("_count", "_hrs_since"))}

import numpy as np  # noqa: E402
is_a = (feat.hospital == "A").to_numpy()
splits = split_patients(feat.patient_id[is_a].unique(), 0.15, 0.15, 42)
I = {n: np.flatnonzero(feat.patient_id.isin(x).to_numpy()) for n, x in zip(("tr", "va", "te"), splits)}
I["ext"] = np.flatnonzero(~is_a)
KEEP = ["patient_id", "hour", "y_6h", "hours_to_onset"]
PARAMS = dict(learning_rate=0.05, num_leaves=63, min_data_in_leaf=200, feature_fraction=0.7,
              bagging_fraction=0.8, bagging_freq=1, num_boost_round=2000)

variants = {
    "baseline_v1feats_y6": ([c for c in ALL if not c.endswith(("_std_6h", "_mean_12h", "_delta_prev"))
                             and c not in ("sirs", "map_below_65", "bun_creat_ratio", "spo2_fio2")], "y_6h"),
    "v2feats_y6": (ALL, "y_6h"),
    "v2feats_y12": (ALL, "y_12h"),
    "v2_no_site_y12": ([c for c in ALL if c not in SITE], "y_12h"),
    "v2_no_site_no_pattern_y12": ([c for c in ALL if c not in SITE | PATTERN], "y_12h"),
    "v2_no_site_y24": ([c for c in ALL if c not in SITE], "y_24h"),
    "v2_no_site_y12_regularized": ([c for c in ALL if c not in SITE], "y_12h"),
}
REG = dict(num_leaves=31, min_data_in_leaf=1000, lambda_l2=10.0, learning_rate=0.03, feature_fraction=0.5)
only = sys.argv[1:]
rows = []
for name, (cols, y) in variants.items():
    if only and name not in only:
        continue
    X = feat[cols]
    b = M.train(X.iloc[I["tr"]], feat[y].iloc[I["tr"]], X.iloc[I["va"]], feat[y].iloc[I["va"]], dict(PARAMS, **(REG if "regularized" in name else {})))
    sc = lambda k: feat[KEEP].iloc[I[k]].assign(risk=b.predict(X.iloc[I[k]], num_iteration=b.best_iteration))  # noqa: E731
    thr = threshold_for_alarm_rate(sc("va"), 0.5)
    row = {"variant": name, "n_feats": len(cols)}
    for tag, k in (("int", "te"), ("ext", "ext")):
        p = sc(k)
        m = alarm_metrics(p, thr)
        row |= {f"{tag}_auroc": roc_auc_score(p.y_6h, p.risk), f"{tag}_auprc": average_precision_score(p.y_6h, p.risk),
                f"{tag}_warned": m["septic_warned_in_window"], f"{tag}_alarms": m["alarms_per_patient_day"]}
    rows.append(row)
    del X
    print(pd.DataFrame([row]).round(3).to_string(index=False), flush=True)
pd.DataFrame(rows).round(3).to_csv("reports/experiments.csv", index=False)
print(pd.DataFrame(rows).round(3).to_string(index=False))
