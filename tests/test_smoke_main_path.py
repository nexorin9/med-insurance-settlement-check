"""主干端到端：一条命令读入样例 → 判定 → 产物可核对且脱敏。"""

from pathlib import Path

from mi_settlement_check.pipeline import run_validation
from mi_settlement_check.workflow.artifacts import scan_directory


def test_main_path_produces_diff(sample_csv: Path, ruleset_path: Path, tmp_path: Path) -> None:
    run = run_validation(sample_csv, ruleset_path, tmp_path / "out")
    diff = (run.out_dir / "diff.md").read_text(encoding="utf-8")
    rule_lines = [line for line in diff.splitlines() if line.startswith("| ") and "R0" in line]
    assert len(rule_lines) >= 3
    assert all(line.count("|") >= 7 for line in rule_lines)
    assert any("〔" in line for line in rule_lines)
    assert (run.out_dir / "summary.json").exists()
    assert run.result.total_violations >= 3


def test_ambiguous_rows_are_quarantined(sample_csv: Path, ruleset_path: Path, tmp_path: Path) -> None:
    run = run_validation(sample_csv, ruleset_path, tmp_path / "out")
    assert run.result.ambiguous
    assert any("清单流水号" in item["reason"] for item in run.result.ambiguous)


def test_outputs_are_desensitized(sample_csv: Path, ruleset_path: Path, tmp_path: Path) -> None:
    run = run_validation(sample_csv, ruleset_path, tmp_path / "out")
    assert scan_directory(run.out_dir) == []
