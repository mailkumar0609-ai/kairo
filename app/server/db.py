"""SQLite storage. One file, no server: easy to run on-premise inside a hospital."""
from __future__ import annotations

import hashlib
import hmac
import time
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone

DEMO = os.environ.get("KAIRO_DEMO") == "1"
DB_PATH = os.environ.get("KAIRO_DB", "/tmp/kairo-demo.db" if DEMO else "kairo.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT,
  role TEXT NOT NULL CHECK (role IN ('nurse','doctor','admin')), salt TEXT NOT NULL, pw_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS patients (id INTEGER PRIMARY KEY, bed TEXT NOT NULL, name TEXT NOT NULL,
  age REAL, gender INTEGER, unit TEXT, admitted_at TEXT NOT NULL, discharged_at TEXT);
CREATE TABLE IF NOT EXISTS observations (id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL, ts TEXT NOT NULL,
  var TEXT NOT NULL, value REAL NOT NULL, user_id INTEGER);
CREATE INDEX IF NOT EXISTS obs_pt ON observations(patient_id, ts);
CREATE TABLE IF NOT EXISTS scores (id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL, ts TEXT NOT NULL,
  risk REAL, news2 INTEGER, reasons TEXT);
CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL, created_at TEXT NOT NULL,
  risk REAL, news2 INTEGER, reasons TEXT, status TEXT NOT NULL DEFAULT 'open',
  ack_by INTEGER, ack_at TEXT, escalated_at TEXT, resolved_by INTEGER, resolved_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, user_id INTEGER, action TEXT, detail TEXT);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    try:
        con.execute("ALTER TABLE scores ADD COLUMN nsets INTEGER")
    except sqlite3.OperationalError:
        pass  # already there
    return con


def hash_pw(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()
    return salt, h


def create_user(con, username: str, password: str, role: str, name: str = "") -> None:
    salt, h = hash_pw(password)
    con.execute("INSERT OR REPLACE INTO users (username,name,role,salt,pw_hash) VALUES (?,?,?,?,?)",
                (username, name or username, role, salt, h))
    con.commit()


def audit(con, user_id: int | None, action: str, detail: dict | str = "") -> None:
    con.execute("INSERT INTO audit (ts,user_id,action,detail) VALUES (?,?,?,?)",
                (now(), user_id, action, json.dumps(detail) if isinstance(detail, dict) else detail))
    con.commit()


def secret() -> bytes:
    """Signing key: KAIRO_SECRET env var, else a random key kept next to the database."""
    if os.environ.get("KAIRO_SECRET"):
        return os.environ["KAIRO_SECRET"].encode()
    path = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), ".kairo_secret")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    return open(path).read().strip().encode()


def make_token(user_id: int, hours: int = 12) -> str:
    """Stateless signed token: works across server restarts and multiple instances."""
    body = f"{user_id}.{int(time.time()) + hours * 3600}"
    sig = hmac.new(secret(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def read_token(token: str) -> int | None:
    try:
        uid, exp, sig = token.split(".")
    except ValueError:
        return None
    good = hmac.new(secret(), f"{uid}.{exp}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, good) or int(exp) < time.time():
        return None
    return int(uid)


def get_setting(con, key: str, default: str) -> str:
    row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(con, key: str, value: str) -> None:
    con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    con.commit()
