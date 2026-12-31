from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


SCHEMA = """
CREATE TABLE IF NOT EXISTS investigations (
    id TEXT PRIMARY KEY,
    input_type TEXT NOT NULL,
    value TEXT NOT NULL,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    requested_modules TEXT NOT NULL DEFAULT '[]',
    selected_modules TEXT NOT NULL DEFAULT '[]',
    error TEXT,
    results TEXT,
    summary TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT
);
CREATE TABLE IF NOT EXISTS module_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id TEXT NOT NULL,
    module TEXT NOT NULL,
    status TEXT NOT NULL,
    summary TEXT,
    error_code TEXT,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    started_at TEXT,
    completed_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id TEXT NOT NULL,
    type TEXT NOT NULL,
    message TEXT NOT NULL,
    data TEXT NOT NULL DEFAULT '{}',
    timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_investigation ON module_runs(investigation_id);
CREATE INDEX IF NOT EXISTS idx_events_investigation ON events(investigation_id);
"""


class Database:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._memory_conn: sqlite3.Connection | None = None
        if str(self.path) == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._memory_conn.row_factory = sqlite3.Row
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        if self._memory_conn is not None:
            with self._lock:
                yield self._memory_conn
                self._memory_conn.commit()
            return
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            with self._lock:
                yield conn
                conn.commit()
        finally:
            conn.close()


def _loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


class InvestigationRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    @staticmethod
    def _row_to_dict(row: sqlite3.Row, include_results: bool = True) -> dict:
        data = {
            "id": row["id"],
            "input_type": row["input_type"],
            "value": row["value"],
            "mode": row["mode"],
            "status": row["status"],
            "requested_modules": _loads(row["requested_modules"], []),
            "selected_modules": _loads(row["selected_modules"], []),
            "error": row["error"],
            "summary": _loads(row["summary"], None),
            "created_at": row["created_at"],
            "started_at": row["started_at"],
            "completed_at": row["completed_at"],
        }
        results = _loads(row["results"], None)
        if include_results:
            data["results"] = results
        else:
            data["evidence_count"] = len((results or {}).get("findings", []))
            data["overall_confidence"] = ((results or {}).get("summary") or {}).get("overall_confidence", 0.0)
            data["module_summary"] = (results or {}).get("modules", [])
        return data

    def create(self, record: dict) -> dict:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO investigations (
                    id, input_type, value, mode, status, requested_modules,
                    selected_modules, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["id"],
                    record["input_type"],
                    record["value"],
                    record["mode"],
                    record["status"],
                    json.dumps(record.get("requested_modules", [])),
                    json.dumps(record.get("selected_modules", [])),
                    record["created_at"],
                ),
            )
        return self.get(record["id"])  # type: ignore[return-value]

    def update(self, investigation_id: str, **fields: Any) -> None:
        allowed = {
            "status",
            "selected_modules",
            "error",
            "results",
            "summary",
            "started_at",
            "completed_at",
            "mode",
        }
        updates = []
        values = []
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key in {"selected_modules", "results", "summary"}:
                value = json.dumps(value)
            updates.append(f"{key} = ?")
            values.append(value)
        if not updates:
            return
        values.append(investigation_id)
        with self.db.connect() as conn:
            conn.execute(
                f"UPDATE investigations SET {', '.join(updates)} WHERE id = ?", values
            )

    def get(self, investigation_id: str) -> dict | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM investigations WHERE id = ?", (investigation_id,)
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def list(self) -> list[dict]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM investigations ORDER BY created_at DESC"
            ).fetchall()
        return [self._row_to_dict(row, include_results=False) for row in rows]

    def count(self) -> int:
        with self.db.connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM investigations").fetchone()
        return int(row["n"])

    # module runs
    def create_run(self, investigation_id: str, module: str, status: str = "pending") -> None:
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO module_runs (investigation_id, module, status) VALUES (?, ?, ?)",
                (investigation_id, module, status),
            )

    def update_run(
        self,
        investigation_id: str,
        module: str,
        *,
        status: str,
        summary: str | None = None,
        error_code: str | None = None,
        duration_ms: int = 0,
        started_at: str | None = None,
        completed_at: str | None = None,
    ) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                UPDATE module_runs
                SET status = ?, summary = ?, error_code = ?, duration_ms = ?,
                    started_at = COALESCE(?, started_at),
                    completed_at = COALESCE(?, completed_at)
                WHERE investigation_id = ? AND module = ?
                """,
                (status, summary, error_code, duration_ms, started_at, completed_at, investigation_id, module),
            )

    def update_run_started(self, investigation_id: str, module: str, started_at: str) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE module_runs SET status = 'running', started_at = ? WHERE investigation_id = ? AND module = ?",
                (started_at, investigation_id, module),
            )

    def delete_runs(self, investigation_id: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM module_runs WHERE investigation_id = ?", (investigation_id,))

    def list_runs(self, investigation_id: str) -> list[dict]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM module_runs WHERE investigation_id = ? ORDER BY id",
                (investigation_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    # events
    def add_event(
        self, investigation_id: str, event_type: str, message: str, data: dict | None = None, timestamp: str = ""
    ) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO events (investigation_id, type, message, data, timestamp) VALUES (?, ?, ?, ?, ?)",
                (investigation_id, event_type, message, json.dumps(data or {}), timestamp),
            )

    def list_events(self, investigation_id: str, limit: int = 200) -> list[dict]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events WHERE investigation_id = ? ORDER BY id ASC LIMIT ?",
                (investigation_id, limit),
            ).fetchall()
        events = []
        for row in rows:
            item = dict(row)
            item["data"] = _loads(item.get("data"), {})
            events.append(item)
        return events
