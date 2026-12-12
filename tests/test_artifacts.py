"""fixed.csv / diff.md 生成、原子写与脱敏中止。"""

from pathlib import Path

import pytest

from mi_settlement_check.engine.results import EvaluationResult
from mi_settlement_check.rules.model import Violation
from mi_settlement_check.workflow import artifacts


def test_fixed_csv_only_confirmed_rows_and_column_order(tmp_path: Path) -> None:
    headers = ["清单流水号", "入院途径", "金额合计"]
    rows = [
        {"_row_number": 1, "清单流水号": "S1", "入院途径": "5", "金额合计": "100.00"},
        {"_row_number": 2, "清单流水号": "S2", "入院途径": "2", "金额合计": "200.00"},
    ]
    target = artifacts.write_fixed_csv(
        tmp_path, headers, rows, {1: {"入院途径": "2"}}, confirmed_row_keys={1}
    )
    text = target.read_text(encoding="utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0].replace("\ufeff", "") == ",".join(headers)
    assert len(lines) == 2 and "S1" in lines[1] and "S2" not in lines[1]
    assert not (tmp_path / "fixed.csv.tmp").exists()


def test_atomic_write_leaves_no_partial_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "diff.md"

    def broken_replace(source: object, dest: object) -> None:
        raise OSError("simulated interruption")

    monkeypatch.setattr(artifacts.os, "replace", broken_replace)
    with pytest.raises(OSError):
        artifacts.atomic_write_text(target, "内容")
    assert not target.exists() and not (tmp_path / "diff.md.tmp").exists()


def test_diff_writes_basis_and_blocks_sensitive(tmp_path: Path) -> None:
    result = EvaluationResult(
        total_rows=2,
        violations=[
            Violation("R002", 1, "入院途径", "5", "医保发〔2021〕34号", "major", "越界", "改为 2")
        ],
    )
    target = artifacts.write_diff(result, tmp_path)
    assert "医保发〔2021〕34号" in target.read_text(encoding="utf-8")

    unsafe = EvaluationResult(
        total_rows=1,
        violations=[
            Violation("R001", 1, "备注", "患者姓名：张三", "测试文号〔2026〕1号", "major", "脱敏")
        ],
    )
    with pytest.raises(artifacts.SensitiveDataError):
        artifacts.write_diff(unsafe, tmp_path / "blocked")
    assert not (tmp_path / "blocked" / "diff.md").exists()
