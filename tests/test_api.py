import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["KAIRO_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from fastapi.testclient import TestClient  # noqa: E402

from app.server import db, main as srv  # noqa: E402

client = TestClient(srv.app)
for u, r in (("n", "nurse"), ("d", "doctor")):
    db.create_user(srv.con, u, "test-pass-123", r)


def login(u):
    tok = client.post("/api/login", json={"username": u, "password": "test-pass-123"}).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def test_full_flow():
    assert client.post("/api/login", json={"username": "n", "password": "wrong"}).status_code == 401
    N, D = login("n"), login("d")
    assert client.post("/api/patients", headers=N, json={"bed": "1", "name": "X", "age": 60, "gender": 1}).status_code == 403
    pid = client.post("/api/patients", headers=D, json={"bed": "1", "name": "X", "age": 60, "gender": 1}).json()["id"]

    bad = client.post(f"/api/patients/{pid}/observations", headers=N, json={"values": {"HR": 900}})
    assert bad.status_code == 422                                     # implausible value rejected
    # very sick vitals -> NEWS2 >= 7 safety-net alert even without a model
    r = client.post(f"/api/patients/{pid}/observations", headers=N, json={"values": {
        "HR": 135, "SBP": 85, "DBP": 50, "Resp": 30, "O2Sat": 89, "Temp": 39.5, "FiO2": 0.4}}).json()
    assert r["news2"] >= 7 and r["alert"] is True
    board = client.get("/api/board", headers=N).json()["patients"]
    aid = board[0]["alert"]["id"]
    assert client.post(f"/api/alerts/{aid}/resolve", headers=N, json={}).status_code == 403  # nurse can't resolve
    assert client.post(f"/api/alerts/{aid}/ack", headers=N, json={}).status_code == 200
    assert client.post(f"/api/alerts/{aid}/resolve", headers=D, json={"note": "fluids + cultures"}).status_code == 200
    actions = [a["action"] for a in client.get("/api/audit", headers=D).json()]
    assert {"alert_created", "alert_ack", "alert_resolve", "observations", "admit"} <= set(actions)


def test_demo_login_disabled_on_real_install():
    assert client.post("/api/demo-login", json={"role": "nurse"}).status_code == 404
    assert client.get("/api/config").json() == {"demo": False}


def test_tampered_token_rejected():
    tok = client.post("/api/login", json={"username": "d", "password": "test-pass-123"}).json()["token"]
    assert client.get("/api/me", headers={"Authorization": f"Bearer {tok[:-1]}0"}).status_code == 401


def test_admin_creates_nurse_who_can_log_in():
    db.create_user(srv.con, "boss", "test-pass-123", "admin")
    A = login("boss")
    r = client.post("/api/users", headers=A, json={"username": "Priya", "name": "Priya K", "role": "nurse", "password": "nurse-pass-1"})
    assert r.status_code == 200 and r.json()["username"] == "priya"
    assert client.post("/api/login", json={"username": "PRIYA", "password": "nurse-pass-1"}).status_code == 200
    N = login("n")
    assert client.post("/api/users", headers=N, json={"username": "x", "name": "x", "role": "admin", "password": "12345678"}).status_code == 403
    assert client.post("/api/users", headers=A, json={"username": "q", "name": "q", "role": "nurse", "password": "short"}).status_code == 422


def test_new_patient_builds_baseline_before_model_alerts():
    D = login("d")
    pid = client.post("/api/patients", headers=D, json={"bed": "B1", "name": "Y", "age": 50, "gender": 0}).json()["id"]
    r = client.post(f"/api/patients/{pid}/observations", headers=D, json={"values": {"HR": 90, "SBP": 120, "Resp": 18}}).json()
    assert r["n_sets"] == 1 and r["reasons"] == [] and r["alert"] is False


def test_demo_endpoints_hidden_on_real_install():
    D = login("d")
    assert client.post("/api/demo/simulate", headers=D).status_code == 404
    assert client.post("/api/demo/reset", headers=D).status_code == 404
    assert client.post("/api/settings/sensitivity", headers=D, json={"level": "high"}).status_code == 403


def test_demo_session_rebuilds_on_another_server_copy():
    """Simulate two server copies: copy B never saw the actions, rebuilds them from the browser's log."""
    import base64
    import subprocess
    import sys as _s
    code = r'''
import os, sys, json, base64, tempfile
os.environ.update(KAIRO_DEMO="1", KAIRO_DEMO_SESSIONS="1", KAIRO_SECRET="t", KAIRO_DB=os.path.join(tempfile.mkdtemp(), "a.db"))
sys.path.insert(0, ".")
from fastapi.testclient import TestClient
from app.server import main as srv
c = TestClient(srv.app)
tok = c.post("/api/demo-login", json={"role": "doctor"}).json()["token"]
H = {"Authorization": "Bearer " + tok}
log = []
def call(method, path, **kw):
    h = dict(H)
    if log: h["X-Demo-Log"] = base64.b64encode("\n".join(log).encode()).decode()
    r = getattr(c, method)(path, headers=h, **kw)
    if "x-demo-event" in r.headers: log.append(base64.b64decode(r.headers["x-demo-event"]).decode())
    return r
call("post", "/api/demo/simulate")
risk_a = [p for p in call("get", "/api/board").json()["patients"] if p["bed"] == "10"][0]["score"]["risk"]
srv._rebuild("")                      # this copy forgets everything (like a different server copy)
risk_b = [p for p in call("get", "/api/board").json()["patients"] if p["bed"] == "10"][0]["score"]["risk"]
plain = [p for p in c.get("/api/board", headers=H).json()["patients"] if p["bed"] == "10"][0]["score"]["risk"]
print(json.dumps([risk_a, risk_b, plain, len(log)]))
'''
    out = subprocess.run([_s.executable, "-c", code], capture_output=True, text=True, cwd=str(ROOT))
    a, b, plain, n = __import__("json").loads(out.stdout.strip().splitlines()[-1])
    assert n == 1 and abs(a - b) < 1e-9 and a > 0.45 and plain < 0.2
