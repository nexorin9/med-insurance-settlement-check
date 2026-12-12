"""行条件分派器：And / Comparison / Nullity。

参考 great_expectations/execution_engine/execution_engine.py 的
``condition_to_filter_clause`` 四路分派；本产品只保留 And / Comparison / Nullity
三类，条件不成立则该行跳过本规则并标 skipped，类型不符也不抛未捕获异常。
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class ConditionOutcome:
    matched: bool
    reason: str = ""


def _comparable(value: Any) -> str | float:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, Decimal)):
        return float(value)
    return str(value).strip()


def _compare(left: Any, right: Any, op: str) -> bool:
    if op in ("in", "not_in"):
        values = right if isinstance(right, (list, tuple, set)) else [right]
        hit = any(_comparable(left) == _comparable(v) for v in values)
        return hit if op == "in" else not hit
    a, b = _comparable(left), _comparable(right)
    if isinstance(a, float) != isinstance(b, float):
        raise TypeError(f"比较两侧类型不符：{left!r} / {right!r}")
    if op == "eq":
        return a == b
    if op == "ne":
        return a != b
    if op == "gt":
        return a > b
    if op == "gte":
        return a >= b
    if op == "lt":
        return a < b
    if op == "lte":
        return a <= b
    raise ValueError(f"未知比较算子 {op!r}")


def evaluate_condition(condition: dict[str, Any] | None, row: dict[str, Any]) -> ConditionOutcome:
    if not condition:
        return ConditionOutcome(True)
    kind = condition.get("kind") or "comparison"
    if kind == "and":
        for child in condition.get("children") or []:
            outcome = evaluate_condition(child, row)
            if not outcome.matched:
                return ConditionOutcome(False, f"and 分支不成立：{outcome.reason}")
        return ConditionOutcome(True)
    if kind == "nullity":
        value = row.get(condition.get("field"))
        op = condition.get("op", "not_null")
        empty = value is None or str(value).strip() == ""
        if op == "not_null":
            return ConditionOutcome(not empty, "字段为空" if empty else "")
        if op == "null":
            return ConditionOutcome(empty, "字段非空" if not empty else "")
        return ConditionOutcome(False, f"未知空值算子 {op!r}")
    if kind == "comparison":
        try:
            matched = _compare(
                row.get(condition.get("field")),
                condition.get("value"),
                str(condition.get("op", "eq")),
            )
            return ConditionOutcome(matched, "" if matched else "比较条件不成立")
        except (TypeError, ValueError) as exc:
            return ConditionOutcome(False, f"条件类型不符：{exc}")
    return ConditionOutcome(False, f"未知条件类型 {kind!r}")


__all__ = ["ConditionOutcome", "evaluate_condition"]
