"""Load the bundled demo ICU (real anonymised PhysioNet histories, fictional names)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "demo" / "demo_icu.json"


def load_demo(con, rescore) -> None:
    now = datetime.now(timezone.utc)
    for p in json.loads(FIXTURE.read_text())["patients"]:
        admitted = now - timedelta(hours=p["hours"])
        cur = con.execute("INSERT INTO patients (bed,name,age,gender,unit,admitted_at) VALUES (?,?,?,?,?,?)",
                          (p["bed"], p["name"], p["age"], p["gender"], p["unit"], admitted.isoformat(timespec="seconds")))
        pid = cur.lastrowid
        con.executemany("INSERT INTO observations (patient_id,ts,var,value,user_id) VALUES (?,?,?,?,NULL)",
                        [(pid, (admitted + timedelta(hours=h)).isoformat(timespec="seconds"), v, val)
                         for h, v, val in p["obs"]])
        con.commit()
        rescore(pid)
