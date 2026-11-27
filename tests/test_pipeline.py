import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from make_synthetic import make_stay  # noqa: E402
from sentinel.features import build_features  # noqa: E402
from sentinel.labels import add_horizon_labels  # noqa: E402


def _stay(septic, seed=0, pid="A_p1"):
    df = make_stay(np.random.default_rng(seed), septic)
    df.insert(0, "patient_id", pid)
    df.insert(1, "hospital", "A")
    df.insert(2, "hour", range(len(df)))
    return df


def test_labels_match_onset_and_drop_post_onset():
    df = _stay(True, seed=3)
    first_pos = int(df.loc[df.SepsisLabel == 1, "hour"].min())
    onset = first_pos + 6
    lab = add_horizon_labels(df, [6])
    assert lab["hour"].max() < onset                    # no post-onset hours
    pos = lab.loc[lab.y_6h == 1, "hour"]
    assert pos.min() == onset - 6 and pos.max() == onset - 1


def test_non_septic_has_no_positive_labels():
    lab = add_horizon_labels(_stay(False, seed=1), [6, 24])
    assert lab[["y_6h", "y_24h"]].sum().sum() == 0


def test_features_are_causal():
    """Features at hour t must not change when future hours are removed."""
    df = _stay(True, seed=5)
    t = len(df) // 2
    full = build_features(df).set_index("hour")
    cut = build_features(df[df.hour <= t]).set_index("hour")
    cols = [c for c in cut.columns if c not in ("patient_id", "hospital")]
    pd.testing.assert_frame_equal(full.loc[:t, cols], cut[cols], check_dtype=False)


def test_news2_scoring():
    from sentinel.scores import news2, qsofa_partial
    df = pd.DataFrame({"Resp_last": [16, 26, np.nan], "O2Sat_last": [98, 90, np.nan],
                       "FiO2_last": [0.21, 0.4, np.nan], "SBP_last": [125, 95, np.nan],
                       "HR_last": [75, 120, np.nan], "Temp_last": [37.0, 39.5, np.nan]})
    assert list(news2(df)) == [0, 3 + 3 + 2 + 2 + 2 + 2, 0]
    assert list(qsofa_partial(df)) == [0, 2, 0]
