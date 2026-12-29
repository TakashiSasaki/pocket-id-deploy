"""Refuse a fresh database on the web-facing socket. Bootstrap uses a private socket."""
import os
import sqlite3
from pathlib import Path

db = Path(os.environ["DB_CONNECTION_STRING"]) / "pocket-id.db"
if not db.is_file() or not db.stat().st_size:
    raise SystemExit("Missing initialized Pocket ID database")
with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
    if not conn.execute("SELECT 1 FROM users WHERE is_admin=1 LIMIT 1").fetchone():
        raise SystemExit("Pocket ID has no administrator")
