# Roadmap

| Version | Timeline | Deliverable | Done when |
|---|---|---|---|
| **v0.1** | Weeks 1–2 | LightGBM sepsis baseline on PhysioNet 2019, dashboard, private repo | External-hospital metrics published in README |
| **v0.2** | Weeks 3–8 | MIMIC-IV + eICU pipeline (via YAIB/MEDS); targets: sepsis, circulatory failure, respiratory failure, AKI (KDIGO ≥2), mortality | Baselines beat NEWS2/SOFA on all targets |
| **v0.3** | Weeks 8–16 | Event-stream transformer (20–150M params), self-supervised pretraining, multi-task fine-tuning | Beats LightGBM on external test (eICU, HiRID, AmsterdamUMCdb) |
| **v0.4** | Weeks 16–24 | Fairness + calibration report, model card, preprint (medRxiv), commercial-use review of all data licenses | Paper submitted |
| **v1.0** | Months 6–12 | Retrospective validation at Indian partner hospital, local recalibration, then silent prospective run | IEC approval + 3-month silent results |
| **v2** | Month 9+ | Disease-onset prediction (years ahead) on longitudinal EHR | — |

## Baselines every model must beat
1. NEWS2 / qSOFA / SOFA scores
2. LightGBM on handcrafted features (this repo)
