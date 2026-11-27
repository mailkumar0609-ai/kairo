# Data access checklist

## Open (start today)
- [ ] PhysioNet/CinC 2019 Sepsis Challenge — `make download`
- [ ] MIMIC-IV demo, eICU demo (physionet.org, open) — for building the v0.2 pipeline early

## Credentialed (apply now, takes 1–4 weeks)
- [ ] Create PhysioNet account with institutional/professional details
- [ ] Complete CITI "Data or Specimens Only Research" course, upload certificate
- [ ] Request credentialed access; sign DUAs for **MIMIC-IV** and **eICU-CRD**
- [ ] HiRID (PhysioNet, credentialed)
- [ ] AmsterdamUMCdb (request via Amsterdam Medical Data Science)
- [ ] SICdb (PhysioNet)

## Rules to follow (from the DUAs — re-read current versions)
- Never share raw data; never upload it to third-party LLM APIs or public repos.
- `data/` is git-ignored. Keep it that way.
- Before releasing weights trained on credentialed data, check PhysioNet's current policy on derived models and run a memorization check.

## Indian hospital validation (v1.0)
- [ ] Identify partner ICU (e.g. AIIMS Patna, IGIMS) and a clinician co-investigator
- [ ] Protocol → Institutional Ethics Committee (IEC) approval; request consent waiver for de-identified retrospective data
- [ ] Data-sharing / processing agreement compliant with DPDP Act 2023
- [ ] Prefer on-premise deployment so data never leaves the hospital
- [ ] Register prospective study on CTRI before the silent run
