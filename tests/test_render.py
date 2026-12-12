"""差异说明两种视图、条款出处与脱敏。"""

from mi_settlement_check.engine.results import EvaluationResult
from mi_settlement_check.rules.model import Violation
from mi_settlement_check.workflow.render import render_diff


def _result() -> EvaluationResult:
    violations = [
        Violation("R002", 2, "入院途径", "5", "医保发〔2021〕34号", "major", "值域越界"),
        Violation("R001", 3, "清单流水号", "", "医保发〔2021〕34号", "blocker", "必填为空"),
        Violation("R004", 4, "主要诊断代码", "ABC", "医保发〔2019〕55号", "blocker", "结构错"),
    ]
    return EvaluationResult(total_rows=10, violations=violations)


def test_two_views_order_and_basis() -> None:
    severity_view = render_diff(_result(), "severity")
    rule_view = render_diff(_result(), "rule")
    assert severity_view.index("R001") < severity_view.index("R002")
    assert "按严重度排序" in severity_view and "按规则分组" in rule_view
    assert "医保发〔2019〕55号" in rule_view
    assert all("〔" in line for line in severity_view.splitlines() if "R00" in line)


def test_no_patient_identifiers() -> None:
    text = render_diff(_result())
    for word in ("姓名", "住院号", "身份证号"):
        assert word not in text
