"""勾稽等式复算与 Decimal 精度。"""

from decimal import Decimal
from pathlib import Path

from mi_settlement_check.rules import reconciliation
from mi_settlement_check.rules.model import Basis, Rule, RuleType, Severity

FEE_FIELDS = reconciliation.FEE_FIELDS
PAY_FIELDS = reconciliation.PAYMENT_FIELDS


def _row(total: Decimal, *, fee: Decimal = Decimal("100.00"), pay: Decimal = Decimal("100.00")) -> dict:
    row = {"_row_number": 1}
    for field in FEE_FIELDS:
        row[field] = Decimal("0.00")
    for field in PAY_FIELDS:
        row[field] = Decimal("0.00")
    row["床位费"] = fee
    row["医保统筹基金支付"] = pay
    row["金额合计"] = total
    return row


def _rule(equation: str) -> Rule:
    return Rule(
        id="R11" if equation == "fee_sum" else "R12",
        type=RuleType.RECONCILIATION, field_path="金额合计",
        basis=Basis("测试文号〔2026〕1号"), severity=Severity.BLOCKER,
        params={"equation": equation, "tolerance": 0.01},
    )


def test_equal_and_differences() -> None:
    assert reconciliation.evaluate(_rule("fee_sum"), _row(Decimal("100.00"))) == []
    one_yuan = reconciliation.evaluate(_rule("fee_sum"), _row(Decimal("101.00")))
    assert one_yuan and one_yuan[0].extra["direction"] == "left_low"
    within = _row(Decimal("100.005"))
    assert reconciliation.evaluate(_rule("fee_sum"), within) == []
    over = _row(Decimal("100.02"))
    assert reconciliation.evaluate(_rule("fee_sum"), over)


def test_payment_equation_and_negative_amount() -> None:
    assert reconciliation.evaluate(_rule("payment_sum"), _row(Decimal("100.00"))) == []
    assert reconciliation.evaluate(_rule("payment_sum"), _row(Decimal("98.00")))
    negative = _row(Decimal("-100.00"), fee=Decimal("-100.00"), pay=Decimal("-100.00"))
    assert reconciliation.evaluate(_rule("fee_sum"), negative) == []


def test_missing_column_is_indeterminate() -> None:
    row = _row(Decimal("100.00"))
    row.pop("化验费")
    violations = reconciliation.evaluate(_rule("fee_sum"), row)
    assert violations and violations[0].extra["status"] == "indeterminate"


def test_empty_amount_is_indeterminate() -> None:
    row = _row(Decimal("100.00"))
    row["金额合计"] = None
    violations = reconciliation.evaluate(_rule("payment_sum"), row)
    assert violations and "不可判定" in violations[0].message


def test_no_float_in_amount_path() -> None:
    source = (Path(__file__).resolve().parents[1] / "src" / "mi_settlement_check" / "rules" / "reconciliation.py").read_text(encoding="utf-8")
    reconciliation.assert_no_float_in_source(source)
