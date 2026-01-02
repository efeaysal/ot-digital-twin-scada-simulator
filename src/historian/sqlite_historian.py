import sqlite3
import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional


class SQLiteHistorian:
    """
    Event + telemetry persistence for OT Digital Twin.
    - events: STATE/ALARM/CMD
    - telemetry: numeric-ish tags (WIP, speed, throughput, states as text ok)
    """

    def __init__(self, db_path: str = "data/historian.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

        # sqlite thread safety: we serialize writes with a lock
        self._lock = threading.Lock()

        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._init_schema()

    def _init_schema(self):
        with self._lock:
            cur = self._conn.cursor()

            cur.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                category TEXT NOT NULL,
                name TEXT NOT NULL,
                severity TEXT,
                details_json TEXT
            );
            """)

            cur.execute("""
            CREATE TABLE IF NOT EXISTS telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                equipment TEXT NOT NULL,
                tag TEXT NOT NULL,
                value TEXT NOT NULL
            );
            """)

            cur.execute("CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_tel_ts ON telemetry(ts);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_tel_eq_tag_ts ON telemetry(equipment, tag, ts);")

            self._conn.commit()

    # --------- Write APIs ---------

    def write_event(self, ts: float, category: str, name: str, severity: Optional[str], details: Dict[str, Any]):
        with self._lock:
            self._conn.execute(
                "INSERT INTO events (ts, category, name, severity, details_json) VALUES (?, ?, ?, ?, ?)",
                (ts, category, name, severity, json.dumps(details, ensure_ascii=False)),
            )
            self._conn.commit()

    def write_telemetry(self, ts: float, equipment: str, tag: str, value: Any):
        # store value as text for simplicity (numbers or enums both ok)
        with self._lock:
            self._conn.execute(
                "INSERT INTO telemetry (ts, equipment, tag, value) VALUES (?, ?, ?, ?)",
                (ts, equipment, tag, str(value)),
            )
            self._conn.commit()

    # --------- Read APIs (UI/Debug) ---------

    def fetch_last_events(self, limit: int = 50):
        with self._lock:
            cur = self._conn.execute(
                "SELECT ts, category, name, severity, details_json FROM events ORDER BY ts DESC LIMIT ?",
                (limit,),
            )
            rows = cur.fetchall()

        out = []
        for ts, category, name, severity, details_json in rows:
            try:
                details = json.loads(details_json) if details_json else {}
            except Exception:
                details = {"raw": details_json}
            out.append({"ts": ts, "category": category, "name": name, "severity": severity, "details": details})
        return out

    def close(self):
        try:
            self._conn.close()
        except Exception:
            pass