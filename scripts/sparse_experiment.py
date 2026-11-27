"""Sparse-data mode: simulate ICUs with manual charting and few lab tests.

    python scripts/sparse_experiment.py --interval 4

Vitals are kept only every `interval` hours (random phase per patient), only a
basic lab panel is kept and each lab value survives with probability `lab_keep`.
EtCO2 is dropped (rarely monitored). Then we
  1. test the FULL-data model on sparse data (how much does it break?)
  2. train a SPARSE-native model on sparse data and test it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import train_baseline  # noqa: E402
from sentinel import model as M  # noqa: E402
from sentinel.data import LABS, VITALS  # noqa: E402
from sentinel.evaluate import alarm_metrics  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

BASIC_LABS = ["Glucose", "Hgb", "Hct", "WBC", "Platelets", "Creatinine", "BUN", "Potassium",
              "Chloride", "Bilirubin_total", "pH", "PaCO2", "HCO3", "Lactate", "FiO2"]


def sparsify(raw: pd.DataFrame, interval: int, lab_keep: float, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    raw = raw.copy()
    phase = raw["patient_id"].map(dict(zip(raw.patient_id.unique(),
                                           rng.integers(0, interval, raw.patient_id.nunique()))))
    charted = ((raw["hour"] + phase) % interval == 0).to_numpy()
    for c in VITALS:
        raw.loc[~charted, c] = np.nan
    raw["EtCO2"] = np.nan
    for c in LABS:
        if c not in BASIC_LABS:
            raw[c] = np.nan
        else:
            raw.loc[rng.random(len(raw)) > lab_keep, c] = np.nan
    return raw


def main(cfg_path: str, interval: int, lab_keep: float) -> None:
    cfg = yaml.safe_load(open(cfg_path))
    tag = f"sparse_{interval}h"
    raw_sparse = Path(f"data/processed/raw_{tag}.parquet")
    if not raw_sparse.exists():
        print(f"sparsifying: vitals every {interval} h, basic labs kept with p={lab_keep}")
        sparsify(pd.read_parquet(cfg["data"]["raw_table"]), interval, lab_keep).to_parquet(raw_sparse, index=False)

    full_model_dir = cfg["output"]["model_dir"]
    scfg = dict(cfg)
    scfg["data"] = dict(cfg["data"], raw_table=str(raw_sparse), features=f"data/processed/features_{tag}.parquet")
    scfg["output"] = {"model_dir": f"models/lgbm_{tag}", "report": f"reports/{tag}_metrics.json"}
    tmp = Path(f"configs/_{tag}.yaml")
    tmp.write_text(yaml.safe_dump(scfg))
    train_baseline.main(str(tmp))  # trains + evaluates the sparse-native model

    # full-data model applied to the sparse data, same test patients
    print("\nfull-data model on sparse data ...")
    booster, meta = M.load(full_model_dir)
    y = f"y_{cfg['task']['primary_horizon']}h"
    keep = ["patient_id", "hospital", "hour", y, "hours_to_onset"]
    feat = pd.read_parquet(scfg["data"]["features"], columns=keep + meta["features"])
    s = cfg["split"]
    is_a = (feat.hospital == s["train_hospital"]).to_numpy()
    _, _, te = train_baseline.split_patients(feat.patient_id[is_a].unique(), s["val_frac"], s["test_frac"], s["seed"])
    sparse_rep = json.loads(Path(scfg["output"]["report"]).read_text())
    full_rep = json.loads(Path(cfg["output"]["report"]).read_text())
    mid = "0.5_alarms_per_day"

    rows = []
    for name, mask in (("internal_test", feat.patient_id.isin(te).to_numpy()),
                       ("external_test", (feat.hospital == s["external_hospital"]).to_numpy())):
        d = feat.loc[mask, keep].assign(risk=booster.predict(feat.loc[mask, meta["features"]],
                                                             num_iteration=booster.best_iteration))
        m = alarm_metrics(d, meta["threshold"])
        f_ref, s_ref = full_rep[name], sparse_rep[name]
        rows += [
            {"test set": name, "setting": "full data, full model", "AUROC": f_ref["auroc"],
             "warned": f_ref["operating_points"][mid]["septic_warned_in_window"],
             "alarms/pt-day": f_ref["operating_points"][mid]["alarms_per_patient_day"]},
            {"test set": name, "setting": f"sparse ({interval} h), full model", "AUROC": roc_auc_score(d[y], d.risk),
             "warned": m["septic_warned_in_window"], "alarms/pt-day": m["alarms_per_patient_day"]},
            {"test set": name, "setting": f"sparse ({interval} h), sparse-native model", "AUROC": s_ref["auroc"],
             "warned": s_ref["operating_points"][mid]["septic_warned_in_window"],
             "alarms/pt-day": s_ref["operating_points"][mid]["alarms_per_patient_day"]},
        ]
    table = pd.DataFrame(rows).to_markdown(index=False, floatfmt=".3f")
    md = (f"# Sparse-data experiment ({interval} h vitals, basic labs at p={lab_keep})\n\n"
          f"Thresholds set on validation for 0.5 alarms/patient-day.\n\n{table}\n")
    Path(f"reports/{tag}_report.md").write_text(md)
    print(md)
    tmp.unlink()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--interval", type=int, default=4)
    ap.add_argument("--lab-keep", type=float, default=0.5)
    a = ap.parse_args()
    main(a.config, a.interval, a.lab_keep)
