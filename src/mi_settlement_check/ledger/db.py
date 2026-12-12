"""SQLite 建表与连接管理：规则版本、批次台账、审计链、模型调用、上传进度。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS ruleset_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version TEXT NOT NULL,
    region TEXT NOT NULL,
    effective_period TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    stored_at TEXT NOT NULL,
    origin TEXT NOT NULL,
    path TEXT NOT NULL,
    UNIQUE(version, region, effective_period)
);
CREATE TABLE IF NOT EXISTS batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_ref TEXT NOT NULL UNIQUE,
    period TEXT NOT NULL,
    region TEXT NOT NULL,
    status TEXT NOT NULL,
    ruleset_version TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    receipt_no TEXT,
    file_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_batches_period_region ON batches(period, region);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_ref TEXT NOT NULL,
    ruleset_version TEXT NOT NULL,
    rule_id TEXT,
    row_number INTEGER,
    field_path TEXT,
    old_value TEXT,
    new_value TEXT,
    operator TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    model_call_id TEXT,
    detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_batch ON audit_events(batch_ref);
CREATE TABLE IF NOT EXISTS model_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_call_id TEXT NOT NULL UNIQUE,
    model TEXT NOT NULL,
    rule_id TEXT,
    row_number INTEGER,
    elapsed_ms REAL NOT NULL,
    degraded INTEGER NOT NULL,
    input_summary TEXT NOT NULL,
    output_summary TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_model_calls_rule_row ON model_calls(rule_id, row_number);
CREATE TABLE IF NOT EXISTS upload_progress (
    batch_ref TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (batch_ref, row_number)
);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db(db_path: str | Path) -> Path:
    path = Path(db_path)
    with connect(path) as connection:
        connection.executescript(SCHEMA)
    return path


def default_db_path(project_root: str | Path) -> Path:
    return Path(project_root) / "data" / "ledger.sqlite3"
