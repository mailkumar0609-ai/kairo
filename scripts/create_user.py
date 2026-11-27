"""Create a user or reset a password, with a password you choose.

    python scripts/create_user.py munna --role admin --name "Munna Kumar"

You are asked for the password (it is not shown while typing).
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
os.environ.setdefault("KAIRO_DB", "kairo.db")
from app.server import db  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("username")
ap.add_argument("--role", choices=["nurse", "doctor", "admin"], default="admin")
ap.add_argument("--name", default="")
a = ap.parse_args()

pw = getpass.getpass("New password (min 8 characters): ")
if len(pw) < 8 or pw != getpass.getpass("Repeat password: "):
    sys.exit("Passwords must match and be at least 8 characters.")
con = db.connect()
db.create_user(con, a.username.strip().lower(), pw, a.role, a.name)
db.audit(con, None, "user_created_or_reset", {"username": a.username, "role": a.role})
print(f"OK: '{a.username.strip().lower()}' ({a.role}) can now sign in at http://localhost:8000")
