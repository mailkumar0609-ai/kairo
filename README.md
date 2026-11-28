# Kairo — ICU early warning

**Early-warning system that predicts ICU patient deterioration hours before it happens — and shows why.**

> ⚠️ Research software. Not a medical device. Not approved for clinical use.

## What it does (v0.1)
Every hour, for every ICU patient, it predicts the risk of **sepsis onset in the next 6 / 12 / 24 hours** from vitals and lab values, and lists the top reasons behind each alert.

Roadmap: circulatory failure, respiratory failure, AKI, mortality → transformer foundation model → disease onset prediction (v2). See [docs/ROADMAP.md](docs/ROADMAP.md).

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

make demo        # synthetic data → full pipeline → model (no download, ~10 s)
make test        # leakage + label tests
make dashboard   # ICU bed board at http://localhost:8501
```

### On real open data (PhysioNet 2019, ~40k ICU stays, no approval needed)
```bash
make download    # ~1 GB
make train       # trains on hospital A, external test on hospital B
```
Metrics are written to `reports/baseline_metrics.json`.

## Clinical app (v0.2)

A web app for the ICU team. It runs on one machine inside the hospital (SQLite, no internet needed).

```bash
python scripts/sparse_experiment.py --interval 4   # once: trains the sparse-data model the app uses
python scripts/seed_demo.py                        # demo ICU + logins (saved to demo_credentials.txt)
uvicorn app.server.main:app --port 8000            # open http://localhost:8000
```

- **Nurses:** enter vitals and labs on a phone or tablet (English/Hindi). Implausible values are rejected, and MAP is calculated automatically.
- **ICU board:** beds sorted by risk, NEWS2, top physiological reasons, and a warning when vitals are overdue (more than 4 h).
- **Alerts:** fire when the model risk is above its threshold, or NEWS2 is 7 or more (safety net), with a 6 h snooze.
  Nurses acknowledge or escalate; unacknowledged alerts auto-escalate after 15 min; only doctors can resolve, with a note.
- **Roles:** nurse / doctor / admin. Every action is in the audit log.

## Key results (PhysioNet 2019, hospital B never seen in training)

| | Kairo | NEWS2 | qSOFA |
|---|---|---|---|
| AUROC (external) | **0.760** | 0.672 | 0.569 |
| Septic patients warned ≤12 h, same alarm load as NEWS2 ≥ 7 | **51%** | 41% | — |
| Septic patients warned ≤12 h, same alarm load as qSOFA ≥ 2 | **40%** | — | 21% |

**Sparse-data mode** (vitals every 4 h, basic labs only, as in many Indian ICUs): a model trained on
full data collapses (AUROC 0.58), while Kairo's sparse-native model keeps AUROC 0.755 on the external hospital.

Details: [docs/RESULTS_clinical.md](docs/RESULTS_clinical.md), [docs/RESULTS_sparse.md](docs/RESULTS_sparse.md).

```bash
python scripts/clinical_report.py              # Kairo vs NEWS2/qSOFA + fairness
python scripts/sparse_experiment.py --interval 4
```

## Project layout
```
src/sentinel/   data.py      load PhysioNet .psv files
                labels.py    horizon labels, post-onset hours dropped
                features.py  causal hourly features (no future data)
                model.py     LightGBM + per-alert explanations
                evaluate.py  AUROC, AUPRC, calibration, alarms/patient-day, lead time
scripts/        download, synthetic data generator, training
app/            Streamlit dashboard
configs/        experiment configs
docs/           roadmap, data access, model card, validation protocol
tests/          pytest
```

## How we evaluate
Not only AUROC. Every result reports: AUPRC, calibration, **alarms per patient-day** at 80% sensitivity, **% of septic patients warned in time**, and **median warning lead time** — on an internal test set *and* an external hospital never seen in training.

## Data
- PhysioNet/CinC 2019 Sepsis Challenge — Reyna et al., *Crit Care Med* 2020. ODC-By 1.0.
- Planned: MIMIC-IV, eICU-CRD, HiRID, AmsterdamUMCdb (credentialed — see [docs/DATA_ACCESS.md](docs/DATA_ACCESS.md)).

## License
Proprietary. Copyright (c) 2026 Munna Kumar. All rights reserved.
Not for redistribution. See [LICENSE](LICENSE).

Third-party data keeps its own license: PhysioNet 2019 data is ODC-By 1.0 (attribution required).
Check each dataset's license for commercial use before training a product model on it.
