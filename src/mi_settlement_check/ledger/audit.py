"""审计事件链（只增不改）与模型调用元数据落库。

没有任何 update/delete 接口；事件含批次、规则集版本、rule_id、行号、字段、
旧值、新值、操作人、时间、model_call_id，可按 rule_id + 行号反查模型调用。
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .db import connect, init_db


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AuditLog:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        init_db(self.db_path)

    def append(self, event: dict[str, Any]) -> int:
        with connect(self.db_path) as db:
            cursor = db.execute(
                "INSERT INTO audit_events(batch_ref,ruleset_version,rule_id,row_number,field_path,old_value,new_value,operator,occurred_at,model_call_id,detail) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    str(event.get("batch_ref") or ""),
                    str(event.get("ruleset_version") or ""),
                    str(event.get("rule_id") or "") or None,
                    int(event.get("row_number") or 0) or None,
                    str(event.get("field_path") or "") or None,
                    str(event.get("old_value") or "") or None,
                    str(event.get("new_value") or "") or None,
                    str(event.get("operator") or "system"),
                    str(event.get("occurred_at") or _now()),
                    str(event.get("model_call_id") or "") or None,
                    str(event.get("detail") or event.get("event") or "") or None,
                ),
            )
            return int(cursor.lastrowid or 0)

    def append_validation_once(self, batch_ref: str, ruleset_version: str) -> bool:
        """同批次同规则版本的校验完成事件只落一条；重放不重复审计。"""
        with connect(self.db_path) as db:
            row = db.execute(
                "SELECT COUNT(*) AS n FROM audit_events WHERE batch_ref=? AND operator='validator' AND detail='validation_completed'",
                (batch_ref,),
            ).fetchone()
        if int(row["n"] if row else 0) > 0:
            return False
        self.append(
            {
                "batch_ref": batch_ref,
                "ruleset_version": ruleset_version,
                "operator": "validator",
                "detail": "validation_completed",
            }
        )
        return True

    def events(self, batch_ref: str) -> list[dict[str, Any]]:
        with connect(self.db_path) as db:
            rows = db.execute(
                "SELECT * FROM audit_events WHERE batch_ref=? ORDER BY id", (batch_ref,)
            ).fetchall()
        return [dict(row) for row in rows]

    def record_model_call(self, metadata: dict[str, Any]) -> None:
        with connect(self.db_path) as db:
            db.execute(
                "INSERT OR REPLACE INTO model_calls(model_call_id,model,rule_id,row_number,elapsed_ms,degraded,input_summary,output_summary,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    str(metadata.get("model_call_id") or ""),
                    str(metadata.get("model") or ""),
                    str(metadata.get("rule_id") or "") or None,
                    int(metadata.get("row_number") or 0) or None,
                    float(metadata.get("elapsed_ms") or 0),
                    1 if metadata.get("degraded") else 0,
                    str(metadata.get("input_summary") or "")[:500],
                    str(metadata.get("output_summary") or "")[:500],
                    str(metadata.get("created_at") or _now()),
                ),
            )

    def model_calls_for(self, rule_id: str, row_number: int) -> list[dict[str, Any]]:
        with connect(self.db_path) as db:
            rows = db.execute(
                "SELECT * FROM model_calls WHERE rule_id=? AND row_number=? ORDER BY id",
                (rule_id, row_number),
            ).fetchall()
        return [dict(row) for row in rows]

    def count_validation_events(self, batch_ref: str) -> int:
        with connect(self.db_path) as db:
            row = db.execute(
                "SELECT COUNT(*) AS n FROM audit_events WHERE batch_ref=? AND operator='validator'",
                (batch_ref,),
            ).fetchone()
        return int(row["n"] if row else 0)


__all__ = ["AuditLog"]
