"""产品主路径：读文件 → 列名归一 → 类型强转 → 批次绑定 → 规则求值 → 产物。

CLI 与桌面 UI 共用这一条引擎，不另起并行实现。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .engine.baseline import compare, write_compare
from .engine.batch import build_batch
from .engine.evaluator import EvaluationContext, evaluate_rows
from .engine.results import EvaluationResult
from .ingest.aliases import HeaderMapping, normalize_headers
from .ingest.coerce import coerce_records
from .ingest.readers import read_table
from .ledger.audit import AuditLog
from .ledger.db import default_db_path
from .rules.compiler import compile_ruleset
from .workflow.artifacts import (
    atomic_write_json,
    build_confirmation_queue,
    write_diff,
)


@dataclass
class ValidationRun:
    batch: Any
    table: Any
    mapping: HeaderMapping
    rows: list[dict[str, Any]]
    coerce_issues: list[dict[str, Any]]
    result: EvaluationResult
    out_dir: Path

    @property
    def summary(self) -> dict[str, Any]:
        return self.result.summary()


def bind_entities(rows: list[dict[str, Any]]) -> None:
    """实体绑定歧义：同流水号多行、或同病例键对应多流水号，均挂起不猜。"""
    from collections import Counter, defaultdict

    id_counts = Counter(str(r.get("清单流水号") or "") for r in rows if r.get("清单流水号"))
    case_to_ids: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        case_key = str(row.get("病例唯一键") or "").strip()
        row_id = str(row.get("清单流水号") or "").strip()
        if case_key:
            case_to_ids[case_key].add(row_id)
    for row in rows:
        row_id = str(row.get("清单流水号") or "").strip()
        case_key = str(row.get("病例唯一键") or "").strip()
        reasons: list[str] = []
        if row_id and id_counts[row_id] > 1:
            reasons.append(f"清单流水号 {row_id} 对应 {id_counts[row_id]} 行")
        if case_key and len(case_to_ids.get(case_key, set())) > 1:
            reasons.append(f"病例唯一键对应 {len(case_to_ids[case_key])} 个流水号")
        if reasons:
            row["_ambiguous"] = True
            row["_ambiguous_reason"] = "；".join(reasons) + "，拒绝并挂起该行"


def p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(len(ordered) * 0.95) - 1))
    return round(ordered[index], 4)


def run_validation(
    input_path: str | Path,
    ruleset_path: str | Path,
    out_dir: str | Path,
    region: str = "*",
    batch_ref: str = "",
    dictionaries_loaded: bool = False,
    sample_cap: int = 20,
) -> ValidationRun:
    source = Path(input_path)
    mapping = normalize_headers(read_table(source).headers)
    table = read_table(source, mapping)
    rows, issues = coerce_records(table.rows)
    bind_entities(rows)
    batch = build_batch(source, rows, region=region, batch_ref=batch_ref)
    target = Path(out_dir) / batch.batch_ref
    target.mkdir(parents=True, exist_ok=True)
    ruleset = compile_ruleset(ruleset_path)
    context = EvaluationContext(
        dictionaries_loaded=dictionaries_loaded,
        region=region,
        batch_ref=batch.batch_ref,
    )
    result = evaluate_rows(rows, ruleset, context, batch.batch_ref, sample_cap)
    result.coerce_issues = [issue.to_dict() for issue in issues]
    AuditLog(default_db_path(Path(__file__).resolve().parents[2])).append_validation_once(
        batch.batch_ref, ruleset.version
    )

    write_diff(result, target)
    atomic_write_json(target / "queue.json", build_confirmation_queue(result))
    atomic_write_json(target / "summary.json", result.summary())
    comparison = compare(result, rows)
    write_compare(comparison, target)
    metrics = {
        "batch_ref": batch.batch_ref,
        "row_count": len(rows),
        "total_elapsed_ms": result.total_elapsed_ms,
        "elapsed_within_60s": result.total_elapsed_ms <= 60_000,
        "p95_latency_ms": p95(result.row_latencies_ms),
        "p95_within_50ms": p95(result.row_latencies_ms) <= 50,
        "hit_rate": result.summary()["hit_rate"],
        "cap_consistency": result.assert_cap_consistency(),
        "sample_cap": sample_cap,
    }
    atomic_write_json(target / "scale_metrics.json", metrics)
    atomic_write_json(target / "batch.json", batch.to_dict())

    run = ValidationRun(batch, table, mapping, rows, result.coerce_issues, result, target)
    # 回填到结果对象，确保后续确认/产物阶段与台账使用同一批次键
    setattr(run, "_source_headers", table.headers)
    return run


def source_headers(run: ValidationRun) -> list[str]:
    return list(run.table.headers)
