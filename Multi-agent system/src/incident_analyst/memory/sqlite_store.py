import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


class EpisodicMemoryStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS episodic_incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id TEXT UNIQUE NOT NULL,
                    service TEXT NOT NULL,
                    incident_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    root_cause TEXT NOT NULL,
                    error_signatures TEXT NOT NULL,
                    postmortem_summary TEXT NOT NULL,
                    evidence_ids_json TEXT NOT NULL,
                    confirmed_by_user INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS episodic_incidents_fts USING fts5(
                    incident_id,
                    service,
                    incident_type,
                    root_cause,
                    error_signatures,
                    postmortem_summary
                );
                """
            )

    def save_incident(
        self,
        *,
        incident_id: str,
        service: str,
        incident_type: str,
        severity: str,
        root_cause: str,
        error_signatures: str,
        postmortem_summary: str,
        evidence_ids: list[str],
        confirmed_by_user: bool = False,
    ) -> None:
        if not confirmed_by_user:
            raise PermissionError("Episodic memory writes require explicit user confirmation")

        now = datetime.utcnow().isoformat() + "Z"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO episodic_incidents (
                    incident_id, service, incident_type, severity, root_cause,
                    error_signatures, postmortem_summary, evidence_ids_json,
                    confirmed_by_user, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(incident_id) DO UPDATE SET
                    service=excluded.service,
                    incident_type=excluded.incident_type,
                    severity=excluded.severity,
                    root_cause=excluded.root_cause,
                    error_signatures=excluded.error_signatures,
                    postmortem_summary=excluded.postmortem_summary,
                    evidence_ids_json=excluded.evidence_ids_json,
                    confirmed_by_user=excluded.confirmed_by_user,
                    created_at=excluded.created_at
                """,
                (
                    incident_id,
                    service,
                    incident_type,
                    severity,
                    root_cause,
                    error_signatures,
                    postmortem_summary,
                    json.dumps(evidence_ids),
                    1,
                    now,
                ),
            )
            conn.execute("DELETE FROM episodic_incidents_fts WHERE incident_id = ?", (incident_id,))
            conn.execute(
                """
                INSERT INTO episodic_incidents_fts (
                    incident_id, service, incident_type, root_cause, error_signatures, postmortem_summary
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (incident_id, service, incident_type, root_cause, error_signatures, postmortem_summary),
            )

    def list_incidents(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT incident_id, service, incident_type, severity, root_cause, created_at
                FROM episodic_incidents
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def search_incidents(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        cleaned = " ".join(part for part in query.replace('"', " ").split() if part)
        if not cleaned:
            return []
        fts_query = " OR ".join(f'"{token}"' for token in cleaned.split())
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT e.incident_id, e.service, e.incident_type, e.severity,
                       e.root_cause, e.error_signatures, e.postmortem_summary, e.created_at
                FROM episodic_incidents_fts f
                JOIN episodic_incidents e ON e.incident_id = f.incident_id
                WHERE episodic_incidents_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (fts_query, limit),
            ).fetchall()
            return [dict(row) for row in rows]
