"""类型强转：int / Decimal / date / datetime，失败显式报错并记录行号与原值。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from .aliases import FIELD_TYPES

DATETIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M", "%Y-%m-%d",
)
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S")


class CoerceError(ValueError):
    """单格类型不符；含行号、字段名、原值。"""


@dataclass(frozen=True)
class CoerceIssue:
    row_number: int
    field_path: str
    raw_value: str
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "row_number": self.row_number,
            "field_path": self.field_path,
            "raw_value": self.raw_value,
            "reason": self.reason,
        }


def coerce_value(field_path: str, raw: Any, expected_type: str) -> Any:
    if raw is None:
        return None
    value = str(raw).strip()
    if value == "":
        return None
    if expected_type in ("str", ""):
        return value
    try:
        if expected_type == "int":
            # 兼容 HIS 导出的 1.0 / 1．0 形态，但不接受非整数值
            normalized = value.replace("．", ".").replace("，", ",")
            if normalized.endswith(".0"):
                normalized = normalized[:-2]
            return int(normalized)
        if expected_type == "decimal":
            cleaned = value.replace(",", "").replace("，", "").replace("￥", "").replace("¥", "")
            number = Decimal(cleaned)
            if not number.is_finite():
                raise InvalidOperation
            return number
        if expected_type == "datetime":
            for fmt in DATETIME_FORMATS:
                try:
                    return datetime.strptime(value, fmt)
                except ValueError:
                    continue
            raise ValueError(f"无法识别的日期时间 {value!r}")
        if expected_type == "date":
            for fmt in DATE_FORMATS:
                try:
                    return datetime.strptime(value[:10], fmt).date()
                except ValueError:
                    continue
            raise ValueError(f"无法识别的日期 {value!r}")
    except (ValueError, InvalidOperation) as exc:
        raise CoerceError(
            f"第 {raw.get('row_number') if hasattr(raw, 'get') else '?'} 行字段 {field_path} 原值 {value!r} 类型不符：{exc}"
        ) from exc
    raise CoerceError(f"字段 {field_path} 声明了未知类型 {expected_type!r}")


def coerce_records(
    records: list[dict[str, str]],
    field_types: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[CoerceIssue]]:
    """逐行强转；不静默置空，失败原值保留并产出结构化 issue。"""
    types = dict(FIELD_TYPES if field_types is None else field_types)
    coerced: list[dict[str, Any]] = []
    issues: list[CoerceIssue] = []
    for raw in records:
        row_number = int(raw.get("_row_number", len(coerced) + 2))
        result: dict[str, Any] = {"_row_number": row_number}
        for key, value in raw.items():
            if key == "_row_number":
                continue
            target = types.get(key, "str")
            try:
                result[key] = coerce_value(key, value, target)
            except CoerceError as exc:
                result[key] = value
                issues.append(CoerceIssue(row_number, key, str(value), str(exc)))
        coerced.append(result)
    return coerced, issues


def mask_case_key(value: Any) -> str:
    """病例键掩码：只保留前 2 位与后 2 位，中间以 * 代替。"""
    text = "" if value is None else str(value)
    if len(text) <= 4:
        return "*" * len(text)
    return f"{text[:2]}{'*' * (len(text) - 4)}{text[-2:]}"
