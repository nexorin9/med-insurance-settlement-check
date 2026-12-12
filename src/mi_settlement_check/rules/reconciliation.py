"""勾稽等式复算（M4）：全部使用 Decimal，禁止 float 中转。

两条核心等式：
* 14 类费用金额之和 = 金额合计；
* 六项支付之和 = 金额合计。

比较前统一按两位小数舍入；差额 > 容差（默认 0.01 元）才判差异并给出方向与差额。
参考：great_expectations 逐行多列求等 ExpectMulticolumnSumToEqual（见 spec.md §开源对照）。
"""

from __future__ import annotations

import ast
from decimal import Decimal, ROUND_HALF_UP, localcontext
from typing import Any

from .model import Basis, Rule, Severity, Violation

FEE_FIELDS = [
    "床位费", "诊察费", "检查费", "化验费", "治疗费", "手术费", "护理费",
    "卫生材料费", "西药费", "中药饮片费", "中成药费", "一般诊疗费", "挂号费", "其他费",
]
PAYMENT_FIELDS = [
    "医保统筹基金支付", "补充医疗保险支付", "医疗救助支付",
    "个人负担", "其他支付", "个人支付",
]

TWOPLACES = Decimal("0.01")


def q2(value: Decimal) -> Decimal:
    """统一保留两位小数（四舍五入）；大金额提升上下文精度，避免 InvalidOperation。"""
    with localcontext() as ctx:
        ctx.prec = max(60, len(value.as_tuple().digits) + 8)
        return value.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def _as_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, str)):
        try:
            return Decimal(str(value).replace(",", ""))
        except Exception:
            return None
    return None


def evaluate_equation(
    equation: str,
    row: dict[str, Any],
    tolerance: Decimal = Decimal("0.01"),
) -> tuple[Decimal, Decimal, Decimal, list[str]]:
    """返回 (left, right, diff, missing_fields)。"""
    fields = FEE_FIELDS if equation == "fee_sum" else PAYMENT_FIELDS
    missing = [f for f in fields if f not in row]
    values = [_as_decimal(row.get(f)) for f in fields]
    left = sum((v for v in values if v is not None), Decimal("0"))
    right = _as_decimal(row.get("金额合计"))
    if right is None:
        missing.append("金额合计")
        right = Decimal("0")
    return q2(left), q2(right), q2(abs(left - right)), missing


def evaluate(rule: Rule, row: dict[str, Any], masked_case_key: str = "") -> list[Violation]:
    equation = str(rule.params.get("equation") or "fee_sum")
    raw_tolerance = rule.params.get("tolerance", 0.01)
    tolerance = Decimal(str(raw_tolerance))
    left, right, diff, missing = evaluate_equation(equation, row, tolerance)
    row_number = int(row.get("_row_number", 0))
    label = "14 类费用之和" if equation == "fee_sum" else "六项支付之和"
    basis = str(rule.basis)
    if missing:
        return [
            Violation(
                rule_id=rule.id,
                row_number=row_number,
                field_path=rule.field_path,
                current_value=f"缺少列：{','.join(missing)}",
                basis=basis,
                severity=rule.severity.value,
                message=f"{label}复算缺少必要金额列，判为不可判定而非通过",
                suggestion_direction="补齐缺失列后重跑校验",
                masked_case_key=masked_case_key,
                extra={"status": "indeterminate"},
            )
        ]
    if diff > tolerance:
        direction = f"{label}比金额合计多 {diff} 元" if left > right else f"{label}比金额合计少 {diff} 元"
        return [
            Violation(
                rule_id=rule.id,
                row_number=row_number,
                field_path=rule.field_path,
                current_value=f"{label}={left}；金额合计={right}；差额={diff}",
                basis=basis,
                severity=rule.severity.value,
                message=f"{label}与金额合计勾稽不等：{direction}",
                suggestion_direction="按费用/支付明细重算金额合计",
                masked_case_key=masked_case_key,
                extra={"diff": str(diff), "direction": "left_high" if left > right else "left_low"},
            )
        ]
    return []


def assert_no_float_in_source(source: str) -> None:
    """金额路径不得出现 float(...) 强制转换（只查真实调用，不查文档字符串）。"""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
            raise AssertionError("勾稽复算路径禁止 float() 中转")
