"""审计链只增不改与模型调用元数据反查。"""

from pathlib import Path

from mi_settlement_check.ledger.audit import AuditLog
from mi_settlement_check.ledger.db import connect


def test_audit_append_only(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "ledger.sqlite3")
    first = log.append(
        {
            "batch_ref": "B1", "ruleset_version": "v1.0", "rule_id": "R002",
            "row_number": 1, "field_path": "入院途径", "old_value": "5",
            "new_value": "2", "operator": "结算专员", "model_call_id": "M1",
        }
    )
    second = log.append({"batch_ref": "B1", "operator": "validator"})
    assert first != second
    events = log.events("B1")
    assert len(events) == 2 and events[0]["model_call_id"] == "M1"
    with connect(log.db_path) as db:
        names = {row["name"] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "audit_events" in names
    assert not hasattr(log, "update") and not hasattr(log, "delete")


def test_model_call_lookup(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "ledger.sqlite3")
    log.record_model_call(
        {
            "model_call_id": "M2", "model": "test-model", "rule_id": "R004",
            "row_number": 7, "elapsed_ms": 12.5, "degraded": True,
            "input_summary": "R004:主要诊断代码", "output_summary": "规则摘要",
        }
    )
    found = log.model_calls_for("R004", 7)
    assert len(found) == 1 and found[0]["degraded"] == 1
