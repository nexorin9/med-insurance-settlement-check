"""1000 行规模验收与可测指标。"""

import json
from pathlib import Path

from mi_settlement_check.pipeline import run_validation


def test_scale_metrics_thresholds(sample_csv: Path, ruleset_path: Path, tmp_path: Path) -> None:
    run = run_validation(sample_csv, ruleset_path, tmp_path / "out")
    metrics = json.loads((run.out_dir / "scale_metrics.json").read_text(encoding="utf-8"))
    assert metrics["row_count"] == 1000
    assert metrics["elapsed_within_60s"] is True
    assert metrics["p95_within_50ms"] is True
    assert metrics["cap_consistency"] is True
    assert 0 <= metrics["hit_rate"] <= 1
    assert metrics["total_elapsed_ms"] <= 60_000
