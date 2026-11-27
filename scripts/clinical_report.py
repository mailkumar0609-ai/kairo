"""Clinical report: Kairo vs NEWS2/qSOFA at matched alarm burden, plus fairness.

    python scripts/clinical_report.py [--config configs/default.yaml]

Comparison is fair by design: for each bedside-score rule (e.g. NEWS2 >= 5) we
measure its alarm rate on the test set, set Kairo's threshold to produce the
SAME alarm rate, then compare how many septic patients each warns in time.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from sentinel import model as M  # noqa: E402
from sentinel.evaluate import alarm_metrics, threshold_for_alarm_rate  # noqa: E402
from sentinel.scores import news2, qsofa_partial  # noqa: E402
from train_baseline import split_patients  # noqa: E402

RULES = {"NEWS2 >= 5": ("news2", 5), "NEWS2 >= 7": ("news2", 7), "qSOFA >= 2 (partial)": ("qsofa", 2)}


def subgroups(df: pd.DataFrame) -> dict[str, np.ndarray]:
    age = df["Age"].to_numpy()
    g = {"age <45": age < 45, "age 45-64": (age >= 45) & (age < 65),
         "age 65-79": (age >= 65) & (age < 80), "age 80+": age >= 80,
         "female": df["Gender"].to_numpy() == 0, "male": df["Gender"].to_numpy() == 1,
         "medical ICU": df["Unit1"].to_numpy() == 1, "surgical ICU": df["Unit2"].to_numpy() == 1}
    return g


def main(cfg_path: str) -> None:
    cfg = yaml.safe_load(open(cfg_path))
    s, t, w, z = cfg["split"], cfg["task"], cfg["task"].get("warning_window_h", 12), cfg["task"].get("snooze_h", 6)
    booster, meta = M.load(cfg["output"]["model_dir"])
    feats, thr_default = meta["features"], meta["threshold"]
    y = f"y_{t['primary_horizon']}h"
    extra = ["patient_id", "hospital", "hour", y, "hours_to_onset", "Age", "Gender", "Unit1", "Unit2",
             "Resp_last", "O2Sat_last", "FiO2_last", "SBP_last", "HR_last", "Temp_last"]
    cols = list(dict.fromkeys(extra + feats))
    feat = pd.read_parquet(cfg["data"]["features"], columns=cols)

    is_a = (feat.hospital == s["train_hospital"]).to_numpy()
    _, _, te_ids = split_patients(feat.patient_id[is_a].unique(), s["val_frac"], s["test_frac"], s["seed"])
    sets = {"internal (hospital A)": feat.patient_id.isin(te_ids).to_numpy(),
            "external (hospital B)": (feat.hospital == s["external_hospital"]).to_numpy()}

    report, md = {}, ["# Kairo clinical report", "",
                      f"Target: sepsis onset; a patient counts as warned if an alarm fires within {w} h "
                      f"before onset. {z} h snooze after each alarm.", ""]
    for name, mask in sets.items():
        d = feat.loc[mask, extra].copy()
        d["risk"] = booster.predict(feat.loc[mask, feats], num_iteration=booster.best_iteration)
        d["news2"], d["qsofa"] = news2(d), qsofa_partial(d)
        r = {"auroc": {k: float(roc_auc_score(d[y], d[k])) for k in ("risk", "news2", "qsofa")}}

        rows = []
        for rule, (col, cut) in RULES.items():
            m_score = alarm_metrics(d, cut, col, w, z)
            k_thr = threshold_for_alarm_rate(d, m_score["alarms_per_patient_day"], "risk", z)
            m_k = alarm_metrics(d, k_thr, "risk", w, z)
            rows.append({"rule": rule, "alarms/pt-day": m_score["alarms_per_patient_day"],
                         "score warned": m_score["septic_warned_in_window"],
                         "Kairo warned": m_k["septic_warned_in_window"],
                         "score false-alarm pts": m_score["nonseptic_patients_with_any_alarm"],
                         "Kairo false-alarm pts": m_k["nonseptic_patients_with_any_alarm"]})
        r["matched_burden"] = rows

        fair = []
        for gname, gm in subgroups(d).items():
            sub = d[gm]
            if sub[y].sum() < 10:
                continue
            m = alarm_metrics(sub, thr_default, "risk", w, z)
            fair.append({"group": gname, "patients": int(sub.patient_id.nunique()),
                         "septic": int(sub.loc[sub.hours_to_onset.notna(), "patient_id"].nunique()),
                         "AUROC": float(roc_auc_score(sub[y], sub["risk"])),
                         "warned": m["septic_warned_in_window"],
                         "alarms/pt-day": m["alarms_per_patient_day"],
                         "false-alarm pts": m["nonseptic_patients_with_any_alarm"]})
        r["fairness"] = fair
        report[name] = r

        md += [f"## {name}", "",
               f"AUROC — Kairo {r['auroc']['risk']:.3f} · NEWS2 {r['auroc']['news2']:.3f} · "
               f"qSOFA {r['auroc']['qsofa']:.3f}", "", "### Same alarm burden, who warns more septic patients?", "",
               pd.DataFrame(rows).to_markdown(index=False, floatfmt=".2f"), "",
               f"### Fairness (Kairo at default threshold {thr_default:.3f})", "",
               pd.DataFrame(fair).to_markdown(index=False, floatfmt=".2f"), ""]

    out = Path("reports")
    out.mkdir(exist_ok=True)
    (out / "clinical_report.json").write_text(json.dumps(report, indent=2))
    (out / "clinical_report.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    main(ap.parse_args().config)
