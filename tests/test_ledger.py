"""SQLite 台账：幂等唯一、单一活动状态、按结算期归档。"""

from pathlib import Path

import pytest

from mi_settlement_check.ledger.db import connect
from mi_settlement_check.ledger.ledger import Ledger


def _ledger(tmp_path: Path) -> Ledger:
    return Ledger(tmp_path / "ledger.sqlite3")


def test_tables_created(tmp_path: Path) -> None:
    ledger = _ledger(tmp_path)
    with connect(ledger.db_path) as db:
        names = {row["name"] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"batches", "audit_events", "model_calls", "ruleset_versions"} <= names


def test_idempotent_upsert_and_archive(tmp_path: Path) -> None:
    ledger = _ledger(tmp_path)
    first = ledger.upsert_batch("B1", "2026-10", "*", "已导入", "v1.0", "KEY1", "hash")
    second = ledger.upsert_batch("B1", "2026-10", "*", "已校验", "v1.0", "KEY1", "hash")
    assert first["id"] == second["id"] and second["status"] == "已导入"
    ledger.upsert_batch("B2", "2026-10", "*", "已导入", "v1.0", "KEY2", "hash2")
    ledger.upsert_batch("B3", "2026-11", "*", "已导入", "v1.0", "KEY3", "hash3")
    assert {row["batch_ref"] for row in ledger.list_by_period("2026-10")} == {"B1", "B2"}
    assert ledger.active_batch(["B1", "B1"]) is not None
    assert ledger.active_batch(["B1", "B2"]) is None


def test_status_only_via_legal_transition(tmp_path: Path) -> None:
    ledger = _ledger(tmp_path)
    ledger.upsert_batch("B4", "2026-10", "*", "已校验", "v1.0", "KEY4", "hash4")
    assert ledger.set_status("B4", "待确认")["status"] == "待确认"
    with pytest.raises(ValueError):
        ledger.set_status("B4", "已提交")


def test_upload_progress(tmp_path: Path) -> None:
    ledger = _ledger(tmp_path)
    ledger.save_upload_progress("B5", "KEY5", [1, 2])
    assert ledger.uploaded_rows("B5", "KEY5") == {1, 2}
