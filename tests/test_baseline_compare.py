"""朴素基线对照与可复现性。"""

from pathlib import Path

from mi_settlement_check.engine.baseline import compare, write_compare
from mi_settlement_check.pipeline import run_validation


def test_compare_fields_and_reproducibility(sample_csv: Path, ruleset_path: Path, tmp_path: Path) -> None:
    first = run_validation(sample_csv, ruleset_path, tmp_path / "out1")
    second = run_validation(sample_csv, ruleset_path, tmp_path / "out2")
    left = compare(first.result, first.rows)
    right = compare(second.result, second.rows)
    assert left["delta"] == left["full_violations"] - left["baseline_violations"]
    assert left["contribution_sum"] == left["delta"]
    assert left == right
    path = write_compare(left, tmp_path / "out1")
    assert path.exists() and path.read_text(encoding="utf-8") == path.read_text(encoding="utf-8")
