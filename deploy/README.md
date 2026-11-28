# Deploying Kairo

Two ways to run Kairo. **Real patient data only ever goes to option 2.**

## 1. Public demo website (demo patients only)
Hosted on Vercel (Mumbai region) from this repo's `main` branch. The host sets `KAIRO_DEMO=1` and `KAIRO_SECRET`.
Demo mode loads 10 anonymised PhysioNet ICU histories with fictional names, offers one-click
"Enter as Nurse / Doctor" buttons, and resets itself. Never enter real patient data on the demo site.

## 2. Hospital installation (real patients, fully offline)
Runs on one computer inside the hospital. Ward tablets and phones on the hospital network open it in a browser.
No patient data leaves the hospital.

### Windows computer
1. Install Python 3.12 from python.org and tick **Add Python to PATH**.
2. Copy the `kairo` folder to the computer, e.g. `C:\Kairo`.
3. In PowerShell inside that folder:
   ```
   powershell -ExecutionPolicy Bypass -File deploy\windows\install.ps1
   ```
   It installs everything, creates the data folder, asks for the first admin account, and puts a **Kairo** icon on the desktop.
4. Double-click **Kairo** on the desktop. The window shows the address for ward tablets (e.g. `http://192.168.1.20:8000`).
5. Add nurses and doctors: sign in as the admin and open the **Staff** tab (or run `scripts\create_user.py`).

**Demo on any Windows computer:** double-click `deploy\windows\start-demo.bat`. It opens a fresh demo ICU at http://localhost:8001 with the **Enter as Nurse / Doctor** buttons, separate from real data.

Tip: give the computer a fixed IP address on the hospital network so the tablet address never changes,
and allow port 8000 in Windows Firewall when Windows asks.

### Linux server (Docker)
```
docker compose -f deploy/docker/docker-compose.yml up -d
docker compose -f deploy/docker/docker-compose.yml exec kairo python scripts/create_user.py icu.admin --role admin
```
Open `http://<server-ip>:8000`. The database and secret key live in the `kairo-data` volume.

### Before using with patients
- Kairo is a **research prototype**, not an approved medical device. Use it only within an approved study
  (e.g. silent validation with IEC approval), never as the basis for clinical decisions.
- Back up `kairo-data/` (Windows) or the `kairo-data` volume (Docker) daily.
- Recalibrate the alert threshold on local data before any alerts are shown to staff.
