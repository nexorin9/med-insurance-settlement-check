"""批次台账封装：唯一幂等键、单一活动状态、按结算期归档。"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..workflow.state import TRANSITIONS
from .db import connect, init_db


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Ledger:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        init_db(self.db_path)

    def upsert_batch(
        self,
        batch_ref: str,
        period: str,
        region: str,
        status: str,
        ruleset_version: str,
        idempotency_key: str,
        file_hash: str,
        receipt_no: str = "",
    ) -> dict[str, Any]:
        """重复幂等键返回既有记录，不产生第二条批次。"""
        now = _now()
        with connect(self.db_path) as db:
            existing = db.execute(
                "SELECT * FROM batches WHERE idempotency_key=?", (idempotency_key,)
            ).fetchone()
            if existing is not None:
                return dict(existing)
            existing_ref = db.execute(
                "SELECT * FROM batches WHERE batch_ref=?", (batch_ref,)
            ).fetchone()
            if existing_ref is not None:
                return dict(existing_ref)
            db.execute(
                "INSERT INTO batches(batch_ref,period,region,status,ruleset_version,idempotency_key,receipt_no,file_hash,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (batch_ref, period, region, status, ruleset_version, idempotency_key,
                 receipt_no or None, file_hash, now, now),
            )
            row = db.execute("SELECT * FROM batches WHERE batch_ref=?", (batch_ref,)).fetchone()
        return dict(row)

    def get_batch(self, batch_ref: str) -> dict[str, Any] | None:
        with connect(self.db_path) as db:
            row = db.execute("SELECT * FROM batches WHERE batch_ref=?", (batch_ref,)).fetchone()
        return dict(row) if row else None

    def active_batch(self, candidates: list[str]) -> dict[str, Any] | None:
        """同一批次只允许一个活动状态；歧义返回 None。"""
        rows = [self.get_batch(ref) for ref in dict.fromkeys(candidates)]
        rows = [row for row in rows if row is not None]
        return rows[0] if len(rows) == 1 else None

    def set_status(self, batch_ref: str, target: str, receipt_no: str = "") -> dict[str, Any]:
        """状态只能经合法迁移写入。"""
        current = self.get_batch(batch_ref)
        if current is None:
            raise KeyError(f"批次不存在：{batch_ref}")
        if target != current["status"] and target not in TRANSITIONS.get(current["status"], set()):
            raise ValueError(f"非法状态迁移：{current['status']} → {target}")
        with connect(self.db_path) as db:
            db.execute(
                "UPDATE batches SET status=?, receipt_no=COALESCE(?, receipt_no), updated_at=? WHERE batch_ref=?",
                (target, receipt_no or None, _now(), batch_ref),
            )
            row = db.execute("SELECT * FROM batches WHERE batch_ref=?", (batch_ref,)).fetchone()
        return dict(row)

    def list_by_period(self, period: str, region: str | None = None) -> list[dict[str, Any]]:
        with connect(self.db_path) as db:
            if region:
                rows = db.execute(
                    "SELECT * FROM batches WHERE period=? AND region=? ORDER BY id",
                    (period, region),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM batches WHERE period=? ORDER BY id", (period,)
                ).fetchall()
        return [dict(row) for row in rows]

    def save_upload_progress(self, batch_ref: str, idempotency_key: str, rows: list[int]) -> None:
        with connect(self.db_path) as db:
            for row_number in rows:
                db.execute(
                    "INSERT INTO upload_progress(batch_ref,idempotency_key,row_number,status,updated_at) "
                    "VALUES(?,?,?,?,?) ON CONFLICT(batch_ref,row_number) DO UPDATE SET status=excluded.status,updated_at=excluded.updated_at",
                    (batch_ref, idempotency_key, row_number, "success", _now()),
                )

    def uploaded_rows(self, batch_ref: str, idempotency_key: str) -> set[int]:
        with connect(self.db_path) as db:
            rows = db.execute(
                "SELECT row_number FROM upload_progress WHERE batch_ref=? AND idempotency_key=? AND status='success'",
                (batch_ref, idempotency_key),
            ).fetchall()
        return {int(row["row_number"]) for row in rows}


__all__ = ["Ledger"]
