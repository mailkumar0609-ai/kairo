"""ICU bed board: current risk per patient + top reasons.

    streamlit run app/dashboard.py

Research prototype only. Not for clinical decisions.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel import model as M  # noqa: E402

MODEL_DIR = ROOT / "models" / "lgbm_baseline"

st.set_page_config(page_title="Kairo", layout="wide")
st.title("Kairo — sepsis early warning (research demo)")
st.caption("⚠️ Research prototype. Not a medical device. Do not use for patient care.")

if not (MODEL_DIR / "model.txt").exists():
    st.error("No trained model found. Run `make train` (or `make demo`) first.")
    st.stop()

booster, meta = M.load(MODEL_DIR)
feats, thr = meta["features"], meta["threshold"]
scored = pd.read_parquet(MODEL_DIR / "scored_test.parquet")

split = st.sidebar.selectbox("Patients from", sorted(scored["split"].unique()))
n_beds = st.sidebar.slider("Beds shown", 5, 50, 20)
pool = scored[scored["split"] == split]

# simulate a "now": each patient's latest available hour
latest = pool.sort_values("hour").groupby("patient_id").tail(1).sample(
    min(n_beds, pool.patient_id.nunique()), random_state=1)
latest = latest.sort_values("risk", ascending=False)
reasons = M.explain(booster, latest[feats])

rows = []
for (_, r), rs in zip(latest.iterrows(), reasons):
    rows.append({
        "Patient": r["patient_id"], "ICU hour": int(r["hour"]),
        "Risk (6h)": round(float(r["risk"]), 3),
        "Alert": "🔴 HIGH" if r["risk"] >= thr else "🟢",
        "HR": r["HR_last"], "MAP": r["MAP_last"], "Resp": r["Resp_last"],
        "Temp": r["Temp_last"], "Lactate": r["Lactate_last"],
        "Top reasons": ", ".join(n for n, v in rs if v > 0) or "—",
    })
st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

st.subheader("Patient trajectory")
pid = st.selectbox("Patient", latest["patient_id"])
traj = pool[pool.patient_id == pid].sort_values("hour").set_index("hour")
c1, c2 = st.columns(2)
c1.line_chart(traj[["risk"]])
c2.line_chart(traj[["HR_last", "MAP_last", "Resp_last"]])
st.caption(f"Alert threshold = {thr:.3f} (set for 80% sensitivity on internal test).")
