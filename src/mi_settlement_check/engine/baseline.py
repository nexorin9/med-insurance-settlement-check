"""朴素基线：仅列存在性 + 类型检查，与全规则集同批对照。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..ingest.aliases import FIELD_TYPES, REQUIRED_FIELDS
from .results import EvaluationResult


def violation_keys(result: EvaluationResult) -> set[tuple[int, str]]:
    return {(v.row_number, v.field_path) for v in result.violations}


def naive_baseline(rows: list[dict[str, Any]], coerce_issues: list[dict[str, Any]] | None = None) -> set[tuple[int, str]]:
    """基线命中集合：必填列缺失或类型不符。"""
    keys: set[tuple[int, str]] = set()
    for row in rows:
        row_number = int(row.get("_row_number", 0))
        for field in REQUIRED_FIELDS:
            value = row.get(field)
            if value is None or str(value).strip() == "":
                keys.add((row_number, field))
        for field, expected in FIELD_TYPES.items():
            value = row.get(field)
            if value in (None, ""):
                continue
            try:
                if expected == "int":
                    int(str(value))
                elif expected == "decimal":
                    from decimal import Decimal
                    Decimal(str(value))
                elif expected in ("datetime", "date"):
                    if not str(value):
                        raise ValueError("空日期")
            except Exception:
                keys.add((row_number, field))
    for issue in coerce_issues or []:
        keys.add((int(issue["row_number"]), str(issue["field_path"])))
    return keys


def compare(result: EvaluationResult, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """产出基线命中数、全规则命中数、差值与每规则贡献度。"""
    baseline = naive_baseline(rows, result.coerce_issues)
    full = violation_keys(result)
    delta = full - baseline
    contributions: dict[str, int] = {}
    attributed: set[tuple[int, str]] = set()
    for violation in sorted(result.violations, key=lambda v: (v.rule_id, v.row_number)):
        key = (violation.row_number, violation.field_path)
        if key in delta and key not in attributed:
            contributions[violation.rule_id] = contributions.get(violation.rule_id, 0) + 1
            attributed.add(key)
    return {
        "batch_ref": result.batch_ref,
        "baseline_violations": len(baseline),
        "full_violations": len(full),
        "delta": len(delta),
        "per_rule_contribution": contributions,
        "contribution_sum": sum(contributions.values()),
        "ruleset_version": result.ruleset_version,
        "deterministic": True,
    }


def write_compare(compare_data: dict[str, Any], out_dir: str | Path) -> Path:
    target = Path(out_dir) / "baseline_compare.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(compare_data, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return target
