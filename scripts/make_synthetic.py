"""Generate fake ICU stays in the exact PhysioNet 2019 .psv format.

Purpose: test the whole pipeline without downloading anything.
These patients are NOT realistic; never report metrics from them.

    python scripts/make_synthetic.py --out data/raw/synthetic --n 400
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel.data import ALL_COLS, LABS  # noqa: E402

NORMAL = {"HR": (85, 12), "O2Sat": (97, 2), "Temp": (37, 0.5), "SBP": (125, 15),
          "MAP": (85, 10), "DBP": (65, 9), "Resp": (18, 4), "EtCO2": (33, 5),
          "Lactate": (1.4, 0.5), "WBC": (10, 3), "Creatinine": (1.0, 0.4), "Platelets": (220, 60)}


def make_stay(rng, septic: bool) -> pd.DataFrame:
    T = int(rng.integers(20, 120))
    onset = int(rng.integers(12, T)) if septic else None
    rows = {c: np.full(T, np.nan) for c in ALL_COLS}
    for c in ALL_COLS:
        if c in NORMAL:
            mu, sd = NORMAL[c]
            rows[c] = rng.normal(mu, sd, T)
        elif c in LABS:
            rows[c] = rng.normal(1, 0.2, T)
    if septic:  # deterioration drifting in over 12h before onset
        ramp = np.clip((np.arange(T) - (onset - 12)) / 12, 0, None)
        for c, k in {"HR": 25, "Temp": 1.3, "Resp": 8, "Lactate": 2.5, "WBC": 6}.items():
            rows[c] += k * ramp
        for c, k in {"SBP": -25, "MAP": -18}.items():
            rows[c] += k * ramp
    for c in LABS:  # labs measured roughly every 8-24h
        mask = rng.random(T) > rng.uniform(1 / 24, 1 / 8)
        rows[c][mask] = np.nan
    for c in ("EtCO2",):
        rows[c][rng.random(T) > 0.1] = np.nan
    vit_mask = rng.random(T) < 0.1
    for c in ("HR", "SBP", "MAP", "DBP", "Resp", "O2Sat", "Temp"):
        rows[c][vit_mask] = np.nan
    unit = int(rng.integers(0, 2))
    rows.update(Age=np.full(T, rng.integers(18, 90)), Gender=np.full(T, rng.integers(0, 2)),
                Unit1=np.full(T, unit), Unit2=np.full(T, 1 - unit),
                HospAdmTime=np.full(T, -rng.uniform(0, 50)), ICULOS=np.arange(1, T + 1))
    lab = np.zeros(T, dtype=int)
    if septic:
        lab[max(0, onset - 6):] = 1
    rows["SepsisLabel"] = lab
    return pd.DataFrame(rows)[ALL_COLS].round(2)


def main(out: str, n: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    for sub in ("training_setA", "training_setB"):
        d = Path(out) / sub
        d.mkdir(parents=True, exist_ok=True)
        for i in range(n):
            make_stay(rng, rng.random() < 0.08).to_csv(d / f"p{sub[-1]}{i:06d}.psv", sep="|", index=False)
    print(f"wrote {2 * n} synthetic stays to {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/raw/synthetic")
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    main(a.out, a.n, a.seed)
