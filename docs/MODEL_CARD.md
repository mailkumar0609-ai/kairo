# Model card — Kairo LightGBM baseline (v0.1)

**Intended use:** research on early prediction of sepsis in adult ICU patients. Hourly risk of Sepsis-3 onset within 6 h.
**Not intended for:** clinical decisions, pediatric/neonatal patients, non-ICU wards.

**Training data:** PhysioNet/CinC 2019, hospital A (internal split by patient).
**External test:** hospital B, never used in training or tuning.

**Inputs:** 8 vitals, 26 labs, demographics, ICU length of stay; features use only past/current data.
**Output:** probability + top-3 contributing features.

**Results (v0.1.1, PhysioNet 2019, evaluated on 6 h sepsis target):**

| | Internal (hospital A) | External (hospital B) |
|---|---|---|
| AUROC | 0.812 | 0.760 |
| AUPRC (prevalence) | 0.064 (0.013) | 0.035 (0.009) |
| Septic patients warned ≤12 h before onset, at ~0.5 alarms/patient-day | 60% | 39% |
| Non-septic patients with any alarm, same setting | 22% | 11% |
| Median warning lead time | 9 h | 9 h |

Alarm thresholds were chosen on the validation set (hospital A) and frozen; 6 h snooze after each alarm.
At the same threshold hospital B produces fewer alarms (0.29/day) — thresholds need local recalibration per site.

**Training setup:** LightGBM, 12 h training target, 208 causal features, hospital-specific columns
(HospAdmTime, Unit1/2, ICULOS) excluded. Experiments: `reports/experiments.csv`.

**Known limitations:** retrospective US data only; label definition from challenge (Sepsis-3 approximation); missingness patterns reflect US charting practice and will differ in Indian ICUs; requires local recalibration before any use. Top features include measurement counts (how often vitals/labs were charted), which partly encode time in ICU and clinician suspicion — these may not transfer to sites with different charting practice.

**Subgroup analysis:** TODO — age bands, sex, ICU unit type.
