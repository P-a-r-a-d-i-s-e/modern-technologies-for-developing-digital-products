from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

from incident_analyst.schemas import ModelUsageRecord, ResourceMetrics, TrajectoryStep


def _probe_nvidia_smi() -> tuple[str, float | None, float | None]:
    binary = shutil.which("nvidia-smi")
    if not binary:
        return "Not available (nvidia-smi binary not found)", None, None
    try:
        proc = subprocess.run(
            [
                binary,
                "--query-gpu=utilization.gpu,memory.used",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return "Not available (nvidia-smi returned no active GPU telemetry)", None, None
        first_line = proc.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in first_line.split(",")]
        util = float(parts[0]) if parts[0] not in {"[N/A]", "N/A", ""} else None
        mem = float(parts[1]) if len(parts) > 1 and parts[1] not in {"[N/A]", "N/A", ""} else None
        return "Available", util, mem
    except Exception as exc:
        return f"Not available ({exc})", None, None


def sample_resources(anchor_path: Path) -> ResourceMetrics:
    vm = psutil.virtual_memory()
    proc = psutil.Process(os.getpid())
    disk = psutil.disk_usage(str(anchor_path if anchor_path.exists() else Path.cwd()))
    cpu = psutil.cpu_percent(interval=0.05)
    gpu_status, gpu_util, gpu_mem = _probe_nvidia_smi()

    return ResourceMetrics(
        cpu_percent=round(cpu, 2),
        ram_used_mb=round(vm.used / (1024 * 1024), 2),
        ram_total_mb=round(vm.total / (1024 * 1024), 2),
        ram_percent=round(vm.percent, 2),
        process_rss_mb=round(proc.memory_info().rss / (1024 * 1024), 2),
        disk_free_gb=round(disk.free / (1024 * 1024 * 1024), 2),
        gpu_status=gpu_status,
        gpu_utilization_percent=gpu_util,
        gpu_memory_used_mb=gpu_mem,
    )


class ObservabilityStore:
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
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL,
                    trace_id TEXT NOT NULL,
                    is_mock INTEGER NOT NULL,
                    verification_status TEXT NOT NULL,
                    validation_valid INTEGER NOT NULL,
                    retry_count INTEGER NOT NULL,
                    duration_ms REAL NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS model_calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    model_family TEXT NOT NULL,
                    is_mock INTEGER NOT NULL,
                    prompt_tokens INTEGER,
                    eval_tokens INTEGER,
                    total_tokens INTEGER,
                    latency_ms REAL NOT NULL,
                    retries INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS resource_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    cpu_percent REAL NOT NULL,
                    ram_used_mb REAL NOT NULL,
                    ram_total_mb REAL NOT NULL,
                    ram_percent REAL NOT NULL,
                    process_rss_mb REAL NOT NULL,
                    disk_free_gb REAL NOT NULL,
                    gpu_status TEXT NOT NULL,
                    gpu_utilization_percent REAL,
                    gpu_memory_used_mb REAL
                );

                CREATE TABLE IF NOT EXISTS trajectories (
                    run_id TEXT PRIMARY KEY,
                    steps_json TEXT NOT NULL
                );
                """
            )

    def record_run(
        self,
        *,
        run_id: str,
        incident_id: str,
        trace_id: str,
        is_mock: bool,
        verification_status: str,
        validation_valid: bool,
        retry_count: int,
        duration_ms: float,
        model_usage: list[ModelUsageRecord],
        resources: list[ResourceMetrics],
        trajectory: list[TrajectoryStep],
    ) -> None:
        now = datetime.utcnow().isoformat() + "Z"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO runs (
                    run_id, incident_id, trace_id, is_mock, verification_status,
                    validation_valid, retry_count, duration_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    incident_id,
                    trace_id,
                    1 if is_mock else 0,
                    verification_status,
                    1 if validation_valid else 0,
                    retry_count,
                    round(duration_ms, 2),
                    now,
                ),
            )
            conn.execute("DELETE FROM model_calls WHERE run_id = ?", (run_id,))
            for u in model_usage:
                conn.execute(
                    """
                    INSERT INTO model_calls (
                        run_id, role, model_name, model_family, is_mock,
                        prompt_tokens, eval_tokens, total_tokens, latency_ms, retries
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        u.role,
                        u.model_name,
                        u.model_family,
                        1 if u.is_mock else 0,
                        u.prompt_tokens,
                        u.eval_tokens,
                        u.total_tokens,
                        u.latency_ms,
                        u.retries,
                    ),
                )
            conn.execute("DELETE FROM resource_snapshots WHERE run_id = ?", (run_id,))
            for res in resources:
                conn.execute(
                    """
                    INSERT INTO resource_snapshots (
                        run_id, cpu_percent, ram_used_mb, ram_total_mb, ram_percent,
                        process_rss_mb, disk_free_gb, gpu_status, gpu_utilization_percent,
                        gpu_memory_used_mb
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        res.cpu_percent,
                        res.ram_used_mb,
                        res.ram_total_mb,
                        res.ram_percent,
                        res.process_rss_mb,
                        res.disk_free_gb,
                        res.gpu_status,
                        res.gpu_utilization_percent,
                        res.gpu_memory_used_mb,
                    ),
                )
            conn.execute(
                "INSERT OR REPLACE INTO trajectories (run_id, steps_json) VALUES (?, ?)",
                (run_id, json.dumps([step.model_dump() for step in trajectory], ensure_ascii=False)),
            )

    def fetch_latest_run(self) -> dict[str, Any] | None:
        with self._connect() as conn:
            run = conn.execute("SELECT * FROM runs ORDER BY created_at DESC LIMIT 1").fetchone()
            if not run:
                return None
            run_dict = dict(run)
            rid = run_dict["run_id"]
            calls = conn.execute("SELECT * FROM model_calls WHERE run_id = ?", (rid,)).fetchall()
            resources = conn.execute("SELECT * FROM resource_snapshots WHERE run_id = ?", (rid,)).fetchall()
            traj = conn.execute("SELECT steps_json FROM trajectories WHERE run_id = ?", (rid,)).fetchone()
            run_dict["model_calls"] = [dict(c) for c in calls]
            run_dict["resources"] = [dict(r) for r in resources]
            run_dict["trajectory"] = json.loads(traj["steps_json"]) if traj else []
            return run_dict

    def fetch_summary_stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            runs = conn.execute("SELECT * FROM runs ORDER BY created_at DESC").fetchall()
            calls = conn.execute("SELECT * FROM model_calls").fetchall()
            return {
                "total_runs": len(runs),
                "runs": [dict(r) for r in runs],
                "model_calls": [dict(c) for c in calls],
            }
