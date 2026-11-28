"""Kairo clinical app: API + web UI.

    uvicorn app.server.main:app --host 0.0.0.0 --port 8000

Research prototype. Not a medical device.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import db
from .engine import Engine

ESCALATE_AFTER_MIN = 15   # unacknowledged alerts auto-escalate to doctors
SNOOZE_H = 6              # no new alert for the same patient within this window
NEWS2_ALERT = 7           # safety net: NEWS2 >= 7 always alerts, model or not
MIN_SETS = 2              # Kairo needs at least 2 charted sets of vitals before its score is used
VITAL_RANGES = {"HR": (20, 250), "SBP": (40, 280), "DBP": (20, 180), "MAP": (20, 200), "Resp": (4, 70),
                "O2Sat": (50, 100), "Temp": (30, 43), "FiO2": (0.21, 1.0), "WBC": (0, 200), "Lactate": (0, 30),
                "Creatinine": (0, 30), "Platelets": (0, 2000), "Glucose": (10, 1500), "BUN": (0, 300),
                "Hgb": (2, 25), "Potassium": (1, 10), "Bilirubin_total": (0, 60), "pH": (6.5, 8.0)}

app = FastAPI(title="Kairo", version="0.2.0")
con = db.connect()
engine = Engine()
STATIC = Path(__file__).parent / "static"


# ---------- demo event recording (see "demo sessions" at the bottom) ----------
def _record(request: Request | None, user: dict, path: str, body: dict) -> None:
    if db.DEMO and request is not None:
        request.state.demo_event = {"p": path, "r": user["role"], "b": body}


# ---------- auth ----------
def current_user(authorization: str = Header(default="")) -> dict:
    uid = db.read_token(authorization.removeprefix("Bearer ").strip())
    row = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone() if uid else None
    if not row:
        raise HTTPException(401, "Not signed in")
    return dict(row)


def require(*roles: str):
    def dep(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, "Not allowed for your role")
        return user
    return dep


class Login(BaseModel):
    username: str
    password: str


@app.post("/api/login")
def login(body: Login):
    row = con.execute("SELECT * FROM users WHERE username=?", (body.username.strip().lower(),)).fetchone()
    if not row or db.hash_pw(body.password, row["salt"])[1] != row["pw_hash"]:
        db.audit(con, None, "login_failed", {"username": body.username})
        raise HTTPException(401, "Wrong username or password")
    db.audit(con, row["id"], "login")
    return {"token": db.make_token(row["id"]), "name": row["name"], "role": row["role"]}


@app.get("/api/config")
def config():
    return {"demo": db.DEMO}


class DemoLogin(BaseModel):
    role: str


@app.post("/api/demo-login")
def demo_login(body: DemoLogin):
    """Public demo only: one-click sign-in as the demo nurse or doctor. Disabled on real installs."""
    if not db.DEMO:
        raise HTTPException(404, "Not available")
    row = con.execute("SELECT * FROM users WHERE role=? ORDER BY id LIMIT 1", (body.role,)).fetchone()
    if not row or body.role not in ("nurse", "doctor"):
        raise HTTPException(400, "Unknown demo role")
    return {"token": db.make_token(row["id"], hours=2), "name": row["name"], "role": row["role"]}


@app.get("/api/me")
def me(user: dict = Depends(current_user)):
    _sync_sensitivity()
    return {k: user[k] for k in ("username", "name", "role")} | {
        "model": getattr(engine, "model_dir", None), "threshold": engine.threshold, "demo": db.DEMO,
        "sensitivity": engine.sensitivity, "levels": engine.levels}


class Sensitivity(BaseModel):
    level: str = Field(pattern=r"^(conservative|standard|high)$")


@app.post("/api/settings/sensitivity")
def set_sensitivity(body: Sensitivity, user: dict = Depends(current_user), request: Request = None):
    """Alert sensitivity: admins on real installs; doctors too on the public demo."""
    if user["role"] != "admin" and not (db.DEMO and user["role"] == "doctor"):
        raise HTTPException(403, "Only an admin can change alert sensitivity")
    db.set_setting(con, "sensitivity", body.level)
    db.audit(con, user["id"], "sensitivity_changed", {"level": body.level})
    _record(request, user, "/api/settings/sensitivity", {"level": body.level})
    return {"ok": True, "level": body.level}


# ---------- patients ----------
class Admit(BaseModel):
    bed: str
    name: str
    age: float = Field(ge=18, le=110)
    gender: int = Field(ge=0, le=1)          # 0 female, 1 male (as in training data)
    unit: str = "medical"                    # medical | surgical


@app.post("/api/patients")
def admit(body: Admit, user: dict = Depends(require("doctor", "admin")), request: Request = None):
    if con.execute("SELECT 1 FROM patients WHERE bed=? AND discharged_at IS NULL", (body.bed,)).fetchone():
        raise HTTPException(409, f"Bed {body.bed} is occupied")
    cur = con.execute("INSERT INTO patients (bed,name,age,gender,unit,admitted_at) VALUES (?,?,?,?,?,?)",
                      (body.bed, body.name, body.age, body.gender, body.unit, db.now()))
    con.commit()
    db.audit(con, user["id"], "admit", {"patient_id": cur.lastrowid, "bed": body.bed})
    _record(request, user, "/api/patients", body.model_dump())
    return {"id": cur.lastrowid}


@app.post("/api/patients/{pid}/discharge")
def discharge(pid: int, user: dict = Depends(require("doctor", "admin")), request: Request = None):
    con.execute("UPDATE patients SET discharged_at=? WHERE id=?", (db.now(), pid))
    con.execute("UPDATE alerts SET status='resolved', resolved_at=?, note='patient discharged' "
                "WHERE patient_id=? AND status!='resolved'", (db.now(), pid))
    con.commit()
    db.audit(con, user["id"], "discharge", {"patient_id": pid})
    _record(request, user, f"/api/patients/{pid}/discharge", {})
    return {"ok": True}


def _patient(pid: int) -> dict:
    p = con.execute("SELECT * FROM patients WHERE id=?", (pid,)).fetchone()
    if not p:
        raise HTTPException(404, "Patient not found")
    return dict(p)


class Observation(BaseModel):
    values: dict[str, float]
    ts: str | None = None   # ISO time; default now


def _sync_sensitivity() -> None:
    engine.sensitivity = db.get_setting(con, "sensitivity", "high" if db.DEMO else "standard")


def rescore(pid: int) -> dict:
    _sync_sensitivity()
    p = _patient(pid)
    obs = [dict(r) for r in con.execute("SELECT ts,var,value FROM observations WHERE patient_id=? ORDER BY ts", (pid,))]
    s = engine.score(obs, p["admitted_at"], p["age"], p["gender"], p["unit"])
    ts = db.now()
    if s["n_sets"] < MIN_SETS:
        s["reasons"] = []  # no trend yet: nothing meaningful to explain
    con.execute("INSERT INTO scores (patient_id,ts,risk,news2,reasons,nsets) VALUES (?,?,?,?,?,?)",
                (pid, ts, s["risk"], s["news2"], json.dumps(s["reasons"]), s["n_sets"]))
    model_ready = s["n_sets"] >= MIN_SETS
    high = (model_ready and s["risk"] is not None and s["risk"] >= engine.threshold) or s["news2"] >= NEWS2_ALERT
    recent = con.execute("SELECT 1 FROM alerts WHERE patient_id=? AND (status!='resolved' OR created_at>?)",
                         (pid, (datetime.now(timezone.utc) - timedelta(hours=SNOOZE_H)).isoformat())).fetchone()
    s["alert"] = False
    if high and not recent:
        con.execute("INSERT INTO alerts (patient_id,created_at,risk,news2,reasons) VALUES (?,?,?,?,?)",
                    (pid, ts, s["risk"], s["news2"], json.dumps(s["reasons"])))
        db.audit(con, None, "alert_created", {"patient_id": pid, "risk": s["risk"], "news2": s["news2"]})
        s["alert"] = True
    con.commit()
    return s


@app.post("/api/patients/{pid}/observations")
def add_observations(pid: int, body: Observation, user: dict = Depends(require("nurse", "doctor", "admin")),
                     request: Request = None):
    p = _patient(pid)
    if p["discharged_at"]:
        raise HTTPException(400, "Patient is discharged")
    vals = {k: v for k, v in body.values.items() if v is not None}
    if "MAP" not in vals and "SBP" in vals and "DBP" in vals:
        vals["MAP"] = round((vals["SBP"] + 2 * vals["DBP"]) / 3, 1)
    for k, v in vals.items():
        if k not in VITAL_RANGES:
            raise HTTPException(422, f"Unknown measurement: {k}")
        lo, hi = VITAL_RANGES[k]
        if not lo <= v <= hi:
            raise HTTPException(422, f"{k}={v} is outside the plausible range {lo}-{hi}. Please re-check.")
    ts = body.ts or db.now()
    con.executemany("INSERT INTO observations (patient_id,ts,var,value,user_id) VALUES (?,?,?,?,?)",
                    [(pid, ts, k, v, user["id"]) for k, v in vals.items()])
    db.audit(con, user["id"], "observations", {"patient_id": pid, "values": vals})
    _record(request, user, f"/api/patients/{pid}/observations", {"values": vals, "ts": ts})
    return rescore(pid)


@app.get("/api/patients/{pid}")
def patient_detail(pid: int, user: dict = Depends(current_user)):
    p = _patient(pid)
    obs = [dict(r) for r in con.execute("SELECT ts,var,value FROM observations WHERE patient_id=? ORDER BY ts", (pid,))]
    scores = [dict(r) for r in con.execute("SELECT ts,risk,news2,reasons,nsets FROM scores WHERE patient_id=? ORDER BY ts", (pid,))]
    return {"patient": p, "observations": obs, "scores": scores}


# ---------- board + alerts ----------
def _auto_escalate() -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=ESCALATE_AFTER_MIN)).isoformat()
    for r in con.execute("SELECT id,patient_id FROM alerts WHERE status='open' AND created_at<?", (cutoff,)).fetchall():
        con.execute("UPDATE alerts SET status='escalated', escalated_at=? WHERE id=?", (db.now(), r["id"]))
        db.audit(con, None, "alert_auto_escalated", {"alert_id": r["id"], "patient_id": r["patient_id"]})
    con.commit()


@app.get("/api/board")
def board(user: dict = Depends(current_user)):
    _sync_sensitivity()
    _auto_escalate()
    out = []
    for p in con.execute("SELECT * FROM patients WHERE discharged_at IS NULL ORDER BY bed"):
        p = dict(p)
        s = con.execute("SELECT ts,risk,news2,reasons,nsets FROM scores WHERE patient_id=? ORDER BY id DESC LIMIT 1",
                        (p["id"],)).fetchone()
        latest = {r["var"]: r["value"] for r in con.execute(
            "SELECT var,value FROM observations WHERE patient_id=? AND id IN "
            "(SELECT MAX(id) FROM observations WHERE patient_id=? GROUP BY var)", (p["id"], p["id"]))}
        last_obs = con.execute("SELECT MAX(ts) FROM observations WHERE patient_id=?", (p["id"],)).fetchone()[0]
        a = con.execute("SELECT * FROM alerts WHERE patient_id=? AND status!='resolved' ORDER BY id DESC LIMIT 1",
                        (p["id"],)).fetchone()
        out.append({**p, "score": dict(s) | {"reasons": json.loads(s["reasons"])} if s else None,
                    "latest": latest, "last_obs": last_obs, "alert": dict(a) if a else None})
    out.sort(key=lambda r: -((r["score"]["risk"] or 0) if (r["score"]["nsets"] or 0) >= MIN_SETS else r["score"]["news2"] / 100)
             if r["score"] else 0)
    return {"patients": out, "threshold": engine.threshold, "sensitivity": engine.sensitivity}


class Resolve(BaseModel):
    note: str = ""


@app.post("/api/alerts/{aid}/{action}")
def alert_action(aid: int, action: str, body: Resolve | None = None, user: dict = Depends(current_user),
                 request: Request = None):
    a = con.execute("SELECT * FROM alerts WHERE id=?", (aid,)).fetchone()
    if not a:
        raise HTTPException(404, "Alert not found")
    if action == "ack":
        con.execute("UPDATE alerts SET status=CASE WHEN status='open' THEN 'acknowledged' ELSE status END, "
                    "ack_by=?, ack_at=? WHERE id=?", (user["id"], db.now(), aid))
    elif action == "escalate":
        con.execute("UPDATE alerts SET status='escalated', escalated_at=? WHERE id=?", (db.now(), aid))
    elif action == "resolve":
        if user["role"] == "nurse":
            raise HTTPException(403, "Only a doctor can resolve an alert")
        con.execute("UPDATE alerts SET status='resolved', resolved_by=?, resolved_at=?, note=? WHERE id=?",
                    (user["id"], db.now(), (body.note if body else ""), aid))
    else:
        raise HTTPException(400, "Unknown action")
    con.commit()
    db.audit(con, user["id"], f"alert_{action}", {"alert_id": aid, "patient_id": a["patient_id"]})
    _record(request, user, f"/api/alerts/{aid}/{action}", {"note": body.note if body else ""})
    return {"ok": True}


# ---------- staff accounts (admin) ----------
class NewUser(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9._-]+$")
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(pattern=r"^(nurse|doctor|admin)$")
    password: str = Field(min_length=8, max_length=128)


@app.get("/api/users")
def list_users(user: dict = Depends(require("admin"))):
    return [dict(r) for r in con.execute("SELECT id, username, name, role FROM users ORDER BY role, username")]


@app.post("/api/users")
def add_user(body: NewUser, user: dict = Depends(require("admin"))):
    """Create a staff account, or reset the password if the username exists."""
    uname = body.username.strip().lower()
    existed = con.execute("SELECT 1 FROM users WHERE username=?", (uname,)).fetchone() is not None
    if existed:
        salt, h = db.hash_pw(body.password)
        con.execute("UPDATE users SET name=?, role=?, salt=?, pw_hash=? WHERE username=?",
                    (body.name, body.role, salt, h, uname))
        con.commit()
    else:
        db.create_user(con, uname, body.password, body.role, body.name)
    db.audit(con, user["id"], "user_reset" if existed else "user_created", {"username": uname, "role": body.role})
    return {"ok": True, "username": uname, "reset": existed}


@app.get("/api/audit")
def audit_log(limit: int = 200, user: dict = Depends(require("admin", "doctor"))):
    rows = con.execute("SELECT a.ts, u.username, a.action, a.detail FROM audit a LEFT JOIN users u ON u.id=a.user_id "
                       "ORDER BY a.id DESC LIMIT ?", (limit,))
    return [dict(r) for r in rows]


@app.get("/favicon.svg")
def favicon():
    return FileResponse(STATIC / "favicon.svg", media_type="image/svg+xml")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


# ---------- demo controls (demo mode only) ----------
def _demo_only(user: dict) -> None:
    if not db.DEMO:
        raise HTTPException(404, "Not available")


@app.post("/api/demo/reset")
def demo_reset(user: dict = Depends(current_user)):
    _demo_only(user)
    for tbl in ("observations", "scores", "alerts", "patients", "audit", "settings"):
        con.execute(f"DELETE FROM {tbl}")
    con.commit()
    _seed_demo()
    _demo_state["key"] = _demo_key("")
    return {"ok": True}


class SimulateAt(BaseModel):
    ts: str | None = None


@app.post("/api/demo/simulate")
def demo_simulate(body: SimulateAt | None = None, user: dict = Depends(current_user), request: Request = None):
    """Bed 10 deteriorates over 16 h: labs worsen while bedside vitals change only mildly."""
    _demo_only(user)
    from datetime import datetime, timedelta, timezone
    row = con.execute("SELECT id FROM patients WHERE bed='10' AND discharged_at IS NULL").fetchone()
    if not row:
        raise HTTPException(400, "Bed 10 is not occupied. Reset the demo first.")
    pid, p = row["id"], _patient(row["id"])
    now = datetime.fromisoformat(body.ts) if body and body.ts else datetime.now(timezone.utc)
    _record(request, user, "/api/demo/simulate", {"ts": now.isoformat(timespec="seconds")})
    con.execute("DELETE FROM alerts WHERE patient_id=?", (pid,))
    con.execute("DELETE FROM scores WHERE patient_id=?", (pid,))
    con.execute("DELETE FROM observations WHERE patient_id=? AND ts>?", (pid, (now - timedelta(hours=17)).isoformat()))
    obs = [dict(r) for r in con.execute("SELECT ts,var,value FROM observations WHERE patient_id=? ORDER BY ts", (pid,))]
    _sync_sensitivity()
    for h, f in ((-16, 0), (-12, .3), (-8, .55), (-4, .8), (0, 1.15)):
        ts = (now + timedelta(hours=h)).isoformat(timespec="seconds")
        v = dict(HR=90 + 18 * f, SBP=120 - 12 * f, DBP=70 - 8 * f, MAP=86 - 9 * f, Resp=18 + 3 * f, O2Sat=97 - f,
                 Temp=37.4 + 1.0 * f, FiO2=0.21, WBC=10 + 11 * f, Lactate=1.5 + 3.0 * f, Creatinine=0.9 + 1.5 * f,
                 Platelets=220 - 120 * f, BUN=16 + 24 * f, Glucose=130 + 60 * f, Bilirubin_total=0.8 + 1.6 * f)
        v = {k: (round(x, 1) if k in ("Temp", "FiO2", "WBC", "Lactate", "Creatinine", "Bilirubin_total") else round(x))
             for k, x in v.items()}
        con.executemany("INSERT INTO observations (patient_id,ts,var,value,user_id) VALUES (?,?,?,?,NULL)",
                        [(pid, ts, k, x) for k, x in v.items()])
        obs += [{"ts": ts, "var": k, "value": x} for k, x in v.items()]
        if h < 0:  # trend points for the chart
            sc = engine.score(obs, p["admitted_at"], p["age"], p["gender"], p["unit"])
            con.execute("INSERT INTO scores (patient_id,ts,risk,news2,reasons,nsets) VALUES (?,?,?,?,?,?)",
                        (pid, ts, sc["risk"], sc["news2"], json.dumps(sc["reasons"]), sc["n_sets"]))
    con.commit()
    db.audit(con, user["id"], "demo_simulation", {"patient_id": pid})
    return rescore(pid) | {"bed": "10", "name": p["name"]}


# ---------- public demo: seed a fresh demo ICU on first start ----------
def _seed_demo() -> None:
    import secrets
    from .demo import load_demo
    if con.execute("SELECT COUNT(*) FROM patients").fetchone()[0]:
        return
    for user, role, name in (("demo.nurse", "nurse", "Nurse Priya (demo)"), ("demo.doctor", "doctor", "Dr. Singh (demo)")):
        if not con.execute("SELECT 1 FROM users WHERE username=?", (user,)).fetchone():
            db.create_user(con, user, secrets.token_urlsafe(16), role, name)
    db.set_setting(con, "sensitivity", "high")
    load_demo(con, rescore)


if db.DEMO:
    _seed_demo()


# ---------- demo sessions: same demo on every server copy ----------
# The hosted demo may run several server copies, each with its own database. Each browser
# keeps a short log of its own demo actions and sends it with every request; a copy whose
# state differs rebuilds that visitor's demo ICU from the log. Visitors never see each other.
import base64  # noqa: E402
import hashlib  # noqa: E402
import re  # noqa: E402
import asyncio  # noqa: E402

_demo_lock = asyncio.Lock()


def _demo_key(joined: str) -> str:
    return hashlib.sha1(joined.encode()).hexdigest()


_demo_state = {"key": _demo_key("")}


def _replay(ev: dict) -> None:
    user = dict(con.execute("SELECT * FROM users WHERE role=? ORDER BY id LIMIT 1", (ev["r"],)).fetchone())
    path, b = ev["p"], ev.get("b") or {}
    try:
        if m := re.fullmatch(r"/api/patients/(\d+)/observations", path):
            add_observations(int(m[1]), Observation(**b), user)
        elif m := re.fullmatch(r"/api/patients/(\d+)/discharge", path):
            discharge(int(m[1]), user)
        elif path == "/api/patients":
            admit(Admit(**b), user)
        elif m := re.fullmatch(r"/api/alerts/(\d+)/(ack|escalate|resolve)", path):
            alert_action(int(m[1]), m[2], Resolve(**b), user)
        elif path == "/api/demo/simulate":
            demo_simulate(SimulateAt(**b), user)
        elif path == "/api/settings/sensitivity":
            set_sensitivity(Sensitivity(**b), user)
    except HTTPException:
        pass  # an action that no longer applies is skipped, as it was refused the first time


def _rebuild(joined: str) -> None:
    for tbl in ("observations", "scores", "alerts", "patients", "audit", "settings"):
        con.execute(f"DELETE FROM {tbl}")
    con.commit()
    _seed_demo()
    for line in filter(None, joined.split("\n")):
        _replay(json.loads(line))
    _demo_state["key"] = _demo_key(joined)


import os  # noqa: E402

# Hosted (Vercel) demo: private demo per visitor. Laptop demo: one shared ICU for all devices.
DEMO_SESSIONS = db.DEMO and (os.environ.get("VERCEL") == "1" or os.environ.get("KAIRO_DEMO_SESSIONS") == "1")

if DEMO_SESSIONS:
    @app.middleware("http")
    async def demo_session(request: Request, call_next):
        if not request.url.path.startswith("/api/") or request.url.path in ("/api/config", "/api/demo-login"):
            return await call_next(request)
        raw = request.headers.get("x-demo-log", "")
        try:
            joined = base64.b64decode(raw).decode() if raw else ""
        except Exception:
            joined = ""
        async with _demo_lock:
            if _demo_state["key"] != _demo_key(joined):
                _rebuild(joined)
            response = await call_next(request)
            ev = getattr(request.state, "demo_event", None)
            if ev is not None and response.status_code < 400:
                line = json.dumps(ev, sort_keys=True, separators=(",", ":"))
                _demo_state["key"] = _demo_key(joined + ("\n" if joined else "") + line)
                response.headers["X-Demo-Event"] = base64.b64encode(line.encode()).decode()
        return response
