"""七类判定算子：存在性 / 值域 / 结构 / 唯一性 / 时间序 / 联动 / 复算。

每个算子返回 violation 明细（rule_id / 行号 / field_path / 现值 / basis /
severity / 建议改值方向），不做布尔化。异常输入不抛未捕获异常。

编码结构依据：domain/dictionaries/医保编码规则_ICD与药品.md
（医保发〔2019〕55号：ICD-10 医保版 6 位、ICD-9-CM-3 6 位、西药 23 位）。
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable

from . import reconciliation
from .model import Rule, RuleType, Violation

MAX_DISPLAY = 80


def _display(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    if len(text) > MAX_DISPLAY:
        return text[:MAX_DISPLAY] + "…（超长字段已截断）"
    return text


def _row_number(row: dict[str, Any]) -> int:
    try:
        return int(row.get("_row_number", 0))
    except (TypeError, ValueError):
        return 0


def _violation(
    rule: Rule,
    row: dict[str, Any],
    field_path: str,
    current: Any,
    message: str,
    masked: str = "",
    **extra: Any,
) -> Violation:
    direction = ""
    if rule.candidate_corrections:
        direction = "；".join(rule.candidate_corrections)
    return Violation(
        rule_id=rule.id,
        row_number=_row_number(row),
        field_path=field_path,
        current_value=_display(current),
        basis=str(rule.basis),
        severity=rule.severity.value,
        message=message,
        suggestion_direction=direction,
        masked_case_key=masked,
        extra=extra,
    )


def _comparable(value: Any) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value).strip()


def existence(rule: Rule, row: dict[str, Any], masked: str = "") -> list[Violation]:
    fields: Iterable[str] = rule.params.get("fields") or [rule.field_path]
    out: list[Violation] = []
    for field in fields:
        value = row.get(field)
        if value is None or _comparable(value) == "":
            out.append(_violation(rule, row, field, value, f"必填字段 {field} 为空", masked))
    return out


def value_set(rule: Rule, row: dict[str, Any], masked: str = "") -> list[Violation]:
    allowed = rule.params.get("allowed") or []
    value = row.get(rule.field_path)
    if value is None or _comparable(value) == "":
        return []  # 空值交给存在性规则，避免重复命中
    if _comparable(value) not in {_comparable(a) for a in allowed}:
        return [
            _violation(
                rule, row, rule.field_path, value,
                f"{rule.field_path} 现值 {_display(value)} 不在允许值域 {allowed} 内",
                masked, allowed=list(allowed),
            )
        ]
    return []


def structure(rule: Rule, row: dict[str, Any], masked: str = "") -> list[Violation]:
    value = row.get(rule.field_path)
    if value is None or _comparable(value) == "":
        return []
    text = _comparable(value)
    pattern = str(rule.params.get("pattern") or "")
    length = rule.params.get("length")
    problems: list[str] = []
    if pattern:
        try:
            if re.fullmatch(pattern, text) is None:
                problems.append(f"不符合编码结构 {pattern}")
        except re.error as exc:
            problems.append(f"规则正则非法：{exc}")
    if length is not None:
        try:
            if len(text) != int(length):
                problems.append(f"位数应为 {length}，实际 {len(text)}")
        except (TypeError, ValueError):
            problems.append("规则 length 参数非法")
    if not problems:
        return []
    return [
        _violation(
            rule, row, rule.field_path, value,
            f"{rule.field_path} 编码结构错误：{'；'.join(problems)}", masked,
        )
    ]


def unique(rule: Rule, row: dict[str, Any], masked: str = "", context: dict[str, Any] | None = None) -> list[Violation]:
    context = context or {}
    field = str(rule.params.get("field") or rule.field_path)
    value = row.get(field)
    if value is None or _comparable(value) == "":
        return []
    forbidden_in = rule.params.get("forbidden_in")
    if forbidden_in:
        markers = rule.params.get("forbidden_markers") or []
        other = _comparable(row.get(forbidden_in))
        hits = [m for m in markers if m in other]
        if hits:
            return [
                _violation(
                    rule, row, forbidden_in, other,
                    f"其他诊断栏出现主要诊断标记 {hits}，主要诊断须唯一", masked,
                )
            ]
        return []
    counts: dict[str, int] = context.get(f"unique_counts:{field}", {})
    if counts.get(_comparable(value), 0) > 1:
        return [
            _violation(
                rule, row, field, value,
                f"{field} {_display(value)} 在本批次重复 {counts[_comparable(value)]} 次", masked,
            )
        ]
    return []


def _as_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if value in (None, ""):
        return None
    text = str(value).strip().replace("/", "-")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def time_order(rule: Rule, row: dict[str, Any], masked: str = "") -> list[Violation]:
    start = _as_datetime(row.get(rule.params.get("start_field", "入院时间")))
    end = _as_datetime(row.get(rule.params.get("end_field", "出院时间")))
    out: list[Violation] = []
    if start and end and start > end:
        out.append(
            _violation(rule, row, "出院时间", row.get("出院时间"),
                       "出院时间早于入院时间，时间序不成立", masked)
        )
    detail_field = str(rule.params.get("detail_field") or "费用明细日期")
    detail = _as_datetime(row.get(detail_field))
    if start and end and detail and not (start <= detail <= end):
        out.append(
            _violation(rule, row, detail_field, row.get(detail_field),
                       "费用明细日期不在入院至出院区间内", masked)
        )
    return out


def linkage(rule: Rule, row: dict[str, Any], masked: str = "") -> list[Violation]:
    when_field = str(rule.params.get("when_field") or rule.field_path)
    when_value = row.get(when_field)
    triggered = False
    if "when_op" in rule.params:
        triggered = rule.params["when_op"] == "not_null" and when_value not in (None, "")
    else:
        values = {_comparable(v) for v in (rule.params.get("when_values") or [])}
        triggered = _comparable(when_value) in values
    if not triggered:
        return []
    required = rule.params.get("require_fields") or []
    out: list[Violation] = []
    for field in required:
        value = row.get(field)
        if value is None or _comparable(value) == "":
            out.append(
                _violation(rule, row, field, value,
                           f"{when_field}={_display(when_value)} 时 {field} 必填", masked)
            )
    return out


def evaluate(rule: Rule, row: dict[str, Any], masked: str = "", context: dict[str, Any] | None = None) -> list[Violation]:
    """按 rule.type 分派到七类算子。"""
    dispatch = {
        RuleType.EXISTENCE: existence,
        RuleType.VALUE_SET: value_set,
        RuleType.STRUCTURE: structure,
        RuleType.UNIQUE: unique,
        RuleType.TIME_ORDER: time_order,
        RuleType.LINKAGE: linkage,
        RuleType.RECONCILIATION: reconciliation.evaluate,
    }
    fn = dispatch.get(rule.type)
    if fn is None:
        return []
    if rule.type == RuleType.UNIQUE:
        return fn(rule, row, masked, context)
    return fn(rule, row, masked)


__all__ = [
    "existence", "value_set", "structure", "unique", "time_order",
    "linkage", "reconciliation", "evaluate",
]
