"""Load PhysioNet/CinC 2019 sepsis challenge PSV files into one table.

Each .psv file = one ICU stay, one row per hour. Training set A and B come
from two different hospitals, which we use as internal vs external test.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

VITALS = ["HR", "O2Sat", "Temp", "SBP", "MAP", "DBP", "Resp", "EtCO2"]
LABS = [
    "BaseExcess", "HCO3", "FiO2", "pH", "PaCO2", "SaO2", "AST", "BUN",
    "Alkalinephos", "Calcium", "Chloride", "Creatinine", "Bilirubin_direct",
    "Glucose", "Lactate", "Magnesium", "Phosphate", "Potassium",
    "Bilirubin_total", "TroponinI", "Hct", "Hgb", "PTT", "WBC",
    "Fibrinogen", "Platelets",
]
STATIC = ["Age", "Gender", "Unit1", "Unit2", "HospAdmTime"]
TIME_COL = "ICULOS"
LABEL_COL = "SepsisLabel"
ALL_COLS = VITALS + LABS + STATIC + [TIME_COL, LABEL_COL]


def load_psv_dir(directory: str | Path, hospital: str) -> pd.DataFrame:
    """Read every .psv file in `directory` and stack them."""
    directory = Path(directory)
    files = sorted(directory.rglob("*.psv"))
    if not files:
        raise FileNotFoundError(f"No .psv files found under {directory}")
    frames = []
    for f in files:
        df = pd.read_csv(f, sep="|")
        missing = set(ALL_COLS) - set(df.columns)
        if missing:
            raise ValueError(f"{f.name}: missing columns {sorted(missing)}")
        df.insert(0, "patient_id", f"{hospital}_{f.stem}")
        df.insert(1, "hospital", hospital)
        df.insert(2, "hour", range(len(df)))
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def build_raw_table(data_root: str | Path, out_path: str | Path) -> pd.DataFrame:
    """Combine training_setA (hospital A) and training_setB (hospital B)."""
    data_root = Path(data_root)
    parts = []
    for sub, hosp in [("training_setA", "A"), ("training_setB", "B")]:
        d = next(data_root.rglob(sub), None)
        if d is not None:
            parts.append(load_psv_dir(d, hosp))
    if not parts:  # flat directory fallback
        parts.append(load_psv_dir(data_root, "A"))
    df = pd.concat(parts, ignore_index=True)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)
    return df
