# Kairo hospital demo — run sheet (about 12 minutes)

## The day before
- [ ] `git pull`, then double-click `deploy\windows\start-demo.bat` **with internet on** (installs anything missing). Check the board opens.
- [ ] Practise the full flow below twice. Use **Reset demo** between runs.
- [ ] Charge the laptop; carry the charger and a phone for hotspot.
- [ ] Backups: open https://kairo-demo-self.vercel.app on your phone, and keep screenshots of the board, the Bed 10 alert and the trend chart.
- [ ] Bring the pitch deck and the validation protocol (Docs) as PDFs.

## On the day (5 min before)
1. Turn on your phone hotspot; connect the laptop to it (hospital Wi-Fi often blocks things).
2. Double-click `start-demo.bat`. Note the "On phones" address it prints.
3. Click **Enter as Doctor**. Click **Reset demo**. Sensitivity shows **High**.

## The flow
**1. The problem (1 min, deck).** Sepsis is caught late; many Indian ICUs chart vitals every 2–4 hours by hand, so tools built for US hospitals fail here.

**2. The ICU board (2 min).** Beds are sorted by risk. Point at:
- Beds 05, 04, 03: red, alert open. These are real anonymised ICU patients, a few hours before sepsis onset.
- Each card: risk score, NEWS2, and **why** (e.g. lactate, WBC, shock index) in plain words.
- "Last charted" turns amber when vitals are overdue (more than 4 h).

**3. The key moment: Kairo sees it before NEWS2 (3 min).** Click **▶ Simulate deterioration (Bed 10)**. Rekha Gupta's chart opens:
- Over 16 hours her **lactate, WBC and urea climb** while bedside vitals change only mildly.
- Kairo's risk score climbs **32 → 52 and crosses the alert line**.
- **NEWS2 is still 6**, below its usual escalation level of 7. *"This is the window Kairo is built for."*
- Close the chart: Bed 10 is now red with an alert.

**4. The nurse's view (2 min).** On your phone (or a second tab), open the "On phones" address and **Enter as Nurse**. Chart a new set of vitals for any bed. Show: works in **Hindi**, rejects impossible values, score updates instantly.

**5. The workflow (2 min).** Back as doctor on Bed 10: **Acknowledge**, then **Resolve** with a note ("cultures sent, antibiotics started"). Open **Audit log**: every action recorded with who and when. Mention: unacknowledged alerts auto-escalate after 15 minutes.

**6. Evidence and next step (2 min, deck).** Results slide, then the ask: *a retrospective validation study at this hospital, led by your ICU team, protocol ready.*

## Numbers to quote (all from testing on a hospital the model never saw)
- With the **same number of alarms**, Kairo warned **51%** of septic patients vs **41% for NEWS2** (NEWS2 ≥ 7 setting), about **9 hours** before onset.
- AUROC **0.76** vs NEWS2 **0.67**.
- On **4-hourly charting with basic labs**: Kairo's sparse-data model **0.755**; a standard model drops to **0.58**.
- Sensitivity is a hospital choice: **High** warned **59%** of septic patients at **~0.7 alerts per patient-day**; **Standard** 42% at ~0.3.

## Questions you will get — honest answers
- **"Is it validated in India?"** Not yet. Tested retrospectively on ~40,000 US ICU stays across two hospitals. Indian validation is exactly what we propose with you.
- **"Is it approved / a medical device?"** No. Research prototype. In a study it runs silently or as decision support; clinical judgement decides. CDSCO process comes after validation.
- **"Where does patient data go?"** Nowhere. It runs on one computer inside the hospital, offline. The public website uses demo data only.
- **"What is the risk score?"** A 0–100 ranking score, not a calibrated probability. The alert line is set from a chosen alarm budget, and is recalibrated on local data before use.
- **"Why is the score only ~20 when NEWS2 is 14?"** Kairo looks for the slow, early pattern hours ahead. Obvious, sudden collapse is what NEWS2 already catches, so NEWS2 ≥ 7 always raises an alert too. They work together.
- **"New patients?"** Kairo needs 2 charted sets for a trend; NEWS2 (≥ 7 alerts) covers patients until then.
- **"Integration with our HIS / monitors?"** Nurse entry works today with no integration. HL7/FHIR or monitor feeds are the next step and depend on your systems.
- **"Cost?"** Pilot is free for the validation study. Pricing after that is per bed per month; set with the first partners.

## Live link vs laptop
- **Laptop demo** (`start-demo.bat`): one shared ICU. Nurse on a phone and doctor on the laptop see the same patients. Use this for the presentation.
- **Live link** (https://kairo-demo-self.vercel.app): every visitor gets their own private demo, so doctors can try it afterwards without disturbing each other.

## If something goes wrong
- Laptop page will not open: the black window shows the error. Use the live link on your phone instead.
- Want to start over: **Reset demo** (as doctor).
- Never type real patient names or data into the demo.
