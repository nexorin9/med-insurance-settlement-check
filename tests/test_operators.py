"""七类算子的命中 / 不命中与异常输入可观测。"""

from datetime import date, datetime
from decimal import Decimal

from mi_settlement_check.rules import operators
from mi_settlement_check.rules.model import Basis, Rule, RuleType, Severity


def _rule(rule_id: str, rule_type: RuleType, field_path: str, **params: object) -> Rule:
    return Rule(
        id=rule_id, type=rule_type, field_path=field_path,
        basis=Basis("测试文号〔2026〕1号"), severity=Severity.MAJOR, params=params,
    )


def test_existence_and_value_set() -> None:
    row = {"_row_number": 1}
    assert operators.existence(_rule("R1", RuleType.EXISTENCE, "清单流水号", fields=["清单流水号"]), row)
    row["清单流水号"] = "S1"
    assert not operators.existence(_rule("R1", RuleType.EXISTENCE, "清单流水号", fields=["清单流水号"]), row)
    rule = _rule("R2", RuleType.VALUE_SET, "入院途径", allowed=[1, 2, 3, 9])
    row["入院途径"] = 5
    assert operators.value_set(rule, row)
    row["入院途径"] = 2
    assert not operators.value_set(rule, row)


def test_structure_icd_and_drug() -> None:
    icd = _rule("R3", RuleType.STRUCTURE, "主要诊断代码", pattern=r"^[A-Z][0-9]{5}$", length=6)
    drug = _rule("R4", RuleType.STRUCTURE, "西药编码", pattern=r"^X[A-Z0-9]{22}$", length=23)
    assert operators.structure(icd, {"_row_number": 1, "主要诊断代码": "J18801"}) == []
    assert len(operators.structure(icd, {"_row_number": 2, "主要诊断代码": "ABC"})) == 1
    assert operators.structure(drug, {"_row_number": 3, "西药编码": "X" + "A" * 22}) == []
    assert len(operators.structure(drug, {"_row_number": 4, "西药编码": "XSHORT"})) == 1


def test_unique_time_linkage_reconciliation() -> None:
    unique = _rule("R5", RuleType.UNIQUE, "清单流水号", field="清单流水号")
    row = {"_row_number": 1, "清单流水号": "DUP"}
    assert operators.unique(unique, row, context={"unique_counts:清单流水号": {"DUP": 2}})
    assert not operators.unique(unique, row, context={"unique_counts:清单流水号": {"DUP": 1}})

    time_rule = _rule("R6", RuleType.TIME_ORDER, "入院时间", start_field="入院时间", end_field="出院时间", detail_field="费用明细日期")
    bad_time = {
        "_row_number": 2,
        "入院时间": datetime(2026, 10, 10),
        "出院时间": datetime(2026, 10, 1),
        "费用明细日期": date(2026, 10, 15),
    }
    assert len(operators.time_order(time_rule, bad_time)) == 2

    link = _rule("R7", RuleType.LINKAGE, "离院方式", when_field="离院方式", when_values=[2, 3], require_fields=["拟接收机构名称"])
    assert operators.linkage(link, {"_row_number": 3, "离院方式": 2})
    assert not operators.linkage(link, {"_row_number": 4, "离院方式": 1})

    recon = _rule("R8", RuleType.RECONCILIATION, "金额合计", equation="fee_sum", tolerance=0.01)
    row = {"_row_number": 5, "床位费": Decimal("100.00"), "金额合计": Decimal("101.00")}
    assert operators.evaluate(recon, row)


def test_abnormal_inputs_do_not_crash() -> None:
    cases = [
        {"_row_number": 1},
        {"_row_number": 2, "主要诊断代码": "长" * 1200},
        {"_row_number": 3, "入院途径": "整数"},
        {"_row_number": 4, "入院时间": None, "出院时间": "not-a-date"},
    ]
    for rule in (
        _rule("R1", RuleType.EXISTENCE, "清单流水号", fields=["清单流水号"]),
        _rule("R2", RuleType.VALUE_SET, "入院途径", allowed=[1, 2]),
        _rule("R3", RuleType.STRUCTURE, "主要诊断代码", pattern=r"^[A-Z][0-9]{5}$"),
        _rule("R4", RuleType.TIME_ORDER, "入院时间", start_field="入院时间", end_field="出院时间"),
    ):
        for row in cases:
            assert isinstance(operators.evaluate(rule, row), list)
