"""行级求值引擎（M4 主干）：读入归一后的行 → 规则集 → 逐条结果。

条件不成立标 skipped；未覆盖字段标 not_covered；字典未装载标 indeterminate；
三者都不计入通过数，也不静默丢弃。
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ..ingest.coerce import mask_case_key
from ..rules import operators
from ..rules.model import RuleSet
from .conditions import evaluate_condition
from .results import EvaluationResult


@dataclass
class EvaluationContext:
    dictionaries_loaded: bool = False
    loaded_dictionaries: set[str] = field(default_factory=set)
    region: str = "*"
    batch_ref: str = ""

    def is_loaded(self, name: str) -> bool:
        return self.dictionaries_loaded and (not self.loaded_dictionaries or name in self.loaded_dictionaries)


def evaluate_rows(
    rows: list[dict[str, Any]],
    ruleset: RuleSet,
    context: EvaluationContext | None = None,
    batch_ref: str = "",
    sample_cap: int = 20,
) -> EvaluationResult:
    ctx = context or EvaluationContext()
    result = EvaluationResult(
        batch_ref=batch_ref or ctx.batch_ref,
        ruleset_version=ruleset.version,
        total_rows=len(rows),
        sample_cap=sample_cap,
    )
    unique_counts: dict[str, Counter[str]] = {}
    for rule in ruleset.rules:
        if rule.type.value == "unique":
            field_name = str(rule.params.get("field") or rule.field_path)
            counter: Counter[str] = Counter(
                str(row.get(field_name, "")).strip()
                for row in rows
                if row.get(field_name) not in (None, "")
            )
            unique_counts[field_name] = counter

    started_all = time.perf_counter()
    for row in rows:
        row_number = int(row.get("_row_number", 0))
        masked = mask_case_key(row.get("病例唯一键"))
        if row.get("_ambiguous"):
            result.ambiguous.append(
                {
                    "row_number": row_number,
                    "reason": row.get("_ambiguous_reason", "实体绑定歧义"),
                    "masked_case_key": masked,
                }
            )
            continue
        started = time.perf_counter()
        for rule in ruleset.rules:
            if rule.coverage.value == "not_covered":
                result.indeterminate.append(
                    {
                        "rule_id": rule.id,
                        "row_number": row_number,
                        "status": "not_covered",
                        "message": "本版未覆盖",
                        "field_path": rule.field_path,
                    }
                )
                continue
            if rule.condition:
                outcome = evaluate_condition(rule.condition, row)
                if not outcome.matched:
                    result.skipped.append(
                        {
                            "rule_id": rule.id,
                            "row_number": row_number,
                            "reason": outcome.reason or "条件不成立",
                        }
                    )
                    continue
            if rule.coverage.value == "dictionary_required":
                dictionary = str(rule.params.get("dictionary") or rule.field_path)
                if not ctx.is_loaded(dictionary):
                    result.indeterminate.append(
                        {
                            "rule_id": rule.id,
                            "row_number": row_number,
                            "status": "indeterminate",
                            "message": f"字典 {dictionary} 未装载，判为不可判定",
                            "field_path": rule.field_path,
                        }
                    )
                    continue
            key = str(rule.params.get("field") or rule.field_path)
            lookup = {f"unique_counts:{k}": v for k, v in unique_counts.items()}
            violations = operators.evaluate(rule, row, masked, lookup)
            for violation in violations:
                if violation.extra.get("status") == "indeterminate":
                    result.indeterminate.append(
                        {
                            "rule_id": rule.id,
                            "row_number": row_number,
                            "status": "indeterminate",
                            "message": violation.message,
                            "field_path": violation.field_path,
                        }
                    )
                else:
                    result.violations.append(violation)
        result.row_latencies_ms.append(round((time.perf_counter() - started) * 1000, 4))
    result.total_elapsed_ms = round((time.perf_counter() - started_all) * 1000, 3)
    result.assert_cap_consistency()
    return result


__all__ = ["EvaluationContext", "evaluate_rows"]
