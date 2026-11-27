"""End-to-end baseline: raw PSV -> labels -> features -> LightGBM -> metrics.

Usage:
    python scripts/train_baseline.py --config configs/default.yaml
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel import model as M  # noqa: E402
from sentinel.data import build_raw_table  # noqa: E402
from sentinel.evaluate import calibration_table, evaluate, threshold_for_alarm_rate  # noqa: E402
from sentinel.features import build_features, feature_columns  # noqa: E402
from sentinel.labels import add_horizon_labels  # noqa: E402


def split_patients(ids: np.ndarray, val_frac: float, test_frac: float, seed: int):
    rng = np.random.default_rng(seed)
    ids = rng.permutation(ids)
    n_te, n_va = int(len(ids) * test_frac), int(len(ids) * val_frac)
    return set(ids[n_te + n_va:]), set(ids[n_te:n_te + n_va]), set(ids[:n_te])


def main(cfg_path: str, reuse: bool = False) -> None:
    cfg = yaml.safe_load(open(cfg_path))
    d, t, s = cfg["data"], cfg["task"], cfg["split"]

    print("1/5 loading raw data ...")
    if Path(d["raw_table"]).exists():
        raw = pd.read_parquet(d["raw_table"])
    else:
        raw = build_raw_table(d["raw_dir"], d["raw_table"])
    print(f"    {raw.patient_id.nunique():,} stays, {len(raw):,} hours")

    import gc
    if reuse and Path(d["features"]).exists():
        print("2-3/5 reusing cached features ...")
        feat = pd.read_parquet(d["features"])
    else:
        print("2/5 labels ...")
        lab = add_horizon_labels(raw, t["horizons"])
        del raw
        print("3/5 features ...")
        feat = build_features(lab)
        label_cols = [f"y_{h}h" for h in t["horizons"]] + ["hours_to_onset"]
        feat[label_cols] = lab.sort_values(["patient_id", "hour"])[label_cols].to_numpy()
        del lab
        Path(d["features"]).parent.mkdir(parents=True, exist_ok=True)
        feat.to_parquet(d["features"], index=False)
    gc.collect()
    feats = [c for c in feature_columns(feat) if not c.startswith("y_") and c != "hours_to_onset"
             and c not in set(cfg.get("exclude_features", []))]

    print("4/5 training ...")
    y_col = f"y_{t['train_horizon'] if 'train_horizon' in t else t['primary_horizon']}h"
    eval_col = f"y_{t['primary_horizon']}h"
    is_a = (feat.hospital == s["train_hospital"]).to_numpy()
    tr_ids, va_ids, te_ids = split_patients(feat.patient_id[is_a].unique(), s["val_frac"], s["test_frac"], s["seed"])
    idx = {n: np.flatnonzero(feat.patient_id.isin(x).to_numpy()) for n, x in
           (("tr", tr_ids), ("va", va_ids), ("te", te_ids))}
    idx["ext"] = np.flatnonzero((feat.hospital == s["external_hospital"]).to_numpy())
    X = feat[feats]
    booster = M.train(X.iloc[idx["tr"]], feat[y_col].iloc[idx["tr"]],
                      X.iloc[idx["va"]], feat[y_col].iloc[idx["va"]], dict(cfg["model"]))

    print("5/5 evaluating ...")
    keep = ["patient_id", "hour", eval_col, "hours_to_onset"]

    def scored(i):
        return feat[keep].iloc[i].assign(risk=booster.predict(X.iloc[i], num_iteration=booster.best_iteration))

    report = {"train_target": y_col, "eval_target": eval_col, "best_iteration": booster.best_iteration,
              "n_features": len(feats)}
    snooze, window = t.get("snooze_h", 6), t.get("warning_window_h", 12)
    budgets = t.get("alarm_budgets", [0.25, 0.5, 1])
    va_s = scored(idx["va"])
    thresholds = {f"{b}_alarms_per_day": threshold_for_alarm_rate(va_s, b, snooze=snooze) for b in budgets}
    report["thresholds_from_val"] = thresholds
    demo = []
    rng = np.random.default_rng(0)
    for name, key in (("internal_test", "te"), ("external_test", "ext")):
        if len(idx[key]) == 0:
            continue
        part = scored(idx[key])
        report[name] = evaluate(part, eval_col, thresholds, window=window, snooze=snooze)
        report[name]["calibration"] = calibration_table(
            part[eval_col].to_numpy(), part["risk"].to_numpy()).round(4).to_dict("records")
        # small demo set for the dashboard: 150 patients incl. septic ones
        pids = part.patient_id.unique()
        sep = part.loc[part.hours_to_onset.notna(), "patient_id"].unique()
        pick = set(rng.choice(sep, min(30, len(sep)), replace=False)) | set(rng.choice(pids, min(120, len(pids)), replace=False))
        m = part.patient_id.isin(pick).to_numpy()
        demo.append(pd.concat([feat.iloc[idx[key][m]][["patient_id", "hour"] + feats].reset_index(drop=True),
                               part.loc[m, ["risk"]].reset_index(drop=True)], axis=1).assign(split=name))

    imp = pd.Series(booster.feature_importance("gain"), index=feats).nlargest(20)
    report["top_features"] = imp.round(1).to_dict()

    out = cfg["output"]
    M.save(booster, feats, out["model_dir"], {"task": y_col,
           "threshold": thresholds[f"{budgets[len(budgets) // 2]}_alarms_per_day"]})
    pd.concat(demo).to_parquet(Path(out["model_dir"]) / "scored_test.parquet", index=False)
    Path(out["report"]).parent.mkdir(parents=True, exist_ok=True)
    Path(out["report"]).write_text(json.dumps(report, indent=2))

    for name in ("internal_test", "external_test"):
        if name in report:
            r = report[name]
            print(f"\n  {name}: AUROC={r.get('auroc', float('nan')):.3f} "
                  f"AUPRC={r.get('auprc', float('nan')):.3f} prevalence={r['prevalence']:.3f} "
                  f"septic patients={r['septic_patients']}")
            print(f"    {'budget':<22}{'alarms/pt-day':>14}{'warned<=12h':>13}"
                  f"{'lead(h)':>9}{'non-septic alarmed':>20}")
            for op, m in r["operating_points"].items():
                lead = m["median_lead_time_h"]
                print(f"    {op:<22}{m['alarms_per_patient_day']:>14.2f}"
                      f"{(m['septic_warned_in_window'] or 0):>13.1%}"
                      f"{(lead if lead is not None else float('nan')):>9.1f}"
                      f"{(m['nonseptic_patients_with_any_alarm'] or 0):>20.1%}")
    print(f"saved model -> {out['model_dir']}, report -> {out['report']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--reuse-features", action="store_true",
                    help="skip feature building and use the cached features file")
    a = ap.parse_args()
    main(a.config, a.reuse_features)
