"""Create demo users and an ICU full of demo patients for the Kairo app.

    python scripts/seed_demo.py            # uses real PhysioNet histories if available

Demo logins (random passwords) are written to demo_credentials.txt (git-ignored).
Patient histories come from the external test hospital (B), sparsified to
4-hourly charting; names are fictional.
"""
from __future__ import annotations

import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
os.chdir(ROOT)

NAMES = ["Ramesh Prasad", "Sunita Devi", "Mohammad Arif", "Kavita Singh", "Anil Kumar", "Pooja Kumari",
         "Rajesh Yadav", "Meena Sharma", "Suresh Paswan", "Rekha Gupta"]
VARS = ["HR", "SBP", "DBP", "MAP", "Resp", "O2Sat", "Temp", "FiO2", "WBC", "Lactate", "Creatinine",
        "Platelets", "Glucose", "BUN", "Hgb", "Potassium", "Bilirubin_total", "pH"]


def load_histories(n_septic: int = 3, n_other: int = 7) -> list[pd.DataFrame]:
    for p in ("data/processed/raw_sparse_4h.parquet", "data/processed/raw.parquet"):
        if Path(p).exists():
            raw = pd.read_parquet(p, filters=[("hospital", "==", "B")])
            if "sparse" not in p:
                from sparse_experiment import sparsify
                raw = sparsify(raw, 4, 0.5)
            break
    else:
        from make_synthetic import make_stay
        rng = np.random.default_rng(1)
        stays = [make_stay(rng, i < n_septic) for i in range(n_septic + n_other)]
        raw = pd.concat([s.assign(patient_id=f"s{i}", hospital="B", hour=range(len(s)))
                         for i, s in enumerate(stays)])
    rng = np.random.default_rng(7)
    out = []
    onset = raw[raw.SepsisLabel == 1].groupby("patient_id")["hour"].min() + 6
    sep_ids = [p for p in onset.index if onset[p] >= 24]
    for pid in rng.choice(sep_ids, n_septic, replace=False):  # cut 3 h before sepsis onset
        out.append(raw[(raw.patient_id == pid) & (raw.hour <= onset[pid] - 3)])
    lengths = raw.groupby("patient_id").size()
    others = [p for p in lengths.index if p not in onset.index and 24 <= lengths[p] <= 120]
    for pid in rng.choice(others, n_other, replace=False):
        out.append(raw[raw.patient_id == pid])
    return out


def main() -> None:
    os.environ.setdefault("KAIRO_DB", "kairo.db")
    from app.server import db, main as srv
    # clear demo data in place (works even while the server is running on Windows)
    for tbl in ("sessions", "observations", "scores", "alerts", "patients", "audit"):
        srv.con.execute(f"DELETE FROM {tbl}")
    srv.con.commit()

    creds = []
    for user, role, name in (("admin", "admin", "Admin"), ("dr.singh", "doctor", "Dr. A. Singh"),
                             ("nurse.priya", "nurse", "Nurse Priya")):
        pw = "kairo-" + secrets.token_hex(3)  # easy to type, still random
        db.create_user(srv.con, user, pw, role, name)
        creds.append(f"{role:7s} {user:12s} {pw}")
    Path("demo_credentials.txt").write_text("Kairo demo logins (local only)\n" + "\n".join(creds) + "\n")

    now = datetime.now(timezone.utc)
    hist = load_histories()
    order = np.random.default_rng(3).permutation(len(hist))
    for bed, i in enumerate(order, start=1):
        h = hist[i]
        hours = int(h.hour.max()) + 1
        admitted = now - timedelta(hours=hours)
        age, gender = float(h.Age.iloc[0]), int(h.Gender.iloc[0])
        unit = "surgical" if h.Unit2.iloc[0] == 1 else "medical"
        cur = srv.con.execute("INSERT INTO patients (bed,name,age,gender,unit,admitted_at) VALUES (?,?,?,?,?,?)",
                              (f"{bed:02d}", NAMES[bed - 1], max(18, age), gender, unit, admitted.isoformat(timespec="seconds")))
        pid = cur.lastrowid
        rows = []
        for _, r in h.iterrows():
            ts = (admitted + timedelta(hours=int(r.hour), minutes=20)).isoformat(timespec="seconds")
            rows += [(pid, ts, v, float(r[v]), None) for v in VARS if v in r and pd.notna(r[v])]
        srv.con.executemany("INSERT INTO observations (patient_id,ts,var,value,user_id) VALUES (?,?,?,?,?)", rows)
        srv.con.commit()
        s = srv.rescore(pid)
        print(f"bed {bed:02d}  {NAMES[bed - 1]:15s} {hours:4d} h  risk={s['risk'] if s['risk'] is None else round(s['risk'], 2)}"
              f"  NEWS2={s['news2']}  alert={s['alert']}")
    print("\nDemo logins saved to demo_credentials.txt")
    print("Start the app:  uvicorn app.server.main:app --port 8000   then open http://localhost:8000")


if __name__ == "__main__":
    main()
