"""归因结构化再校验：条款引用、建议改值、rationale 与合法路径。"""

from mi_settlement_check.attribution.schema import AttributionOutput, validate_output
from mi_settlement_check.rules.model import Basis, Rule, RuleType, Severity

RULE = Rule(
    "R002", RuleType.VALUE_SET, "入院途径", Basis("测试文号〔2026〕1号"),
    Severity.MAJOR, params={"allowed": [1, 2, 3, 9]},
)
CANDIDATES = ["R002", "R015"]
BASE = {
    "verdict": "attributed",
    "error_cause_code": "VALUE_SET",
    "suggested_value": "2",
    "citation_rule_ids": ["R002"],
    "rationale": "按入院登记纠正",
}


def _validate(payload: dict[str, object]) -> tuple[AttributionOutput | None, list[str]]:
    return validate_output(payload, RULE, CANDIDATES)


def test_out_of_scope_citation_fails() -> None:
    output, errors = _validate({**BASE, "citation_rule_ids": ["R999"]})
    assert output is None and errors and "子集" in " ".join(errors)


def test_illegal_suggested_value_fails() -> None:
    output, errors = _validate({**BASE, "suggested_value": "7"})
    assert output is None and errors and "复校" in " ".join(errors)


def test_empty_rationale_fails() -> None:
    output, errors = _validate({**BASE, "rationale": ""})
    assert output is None and errors and any("rationale" in e for e in errors)


def test_valid_output_passes() -> None:
    output, errors = _validate(BASE)
    assert output is not None and errors == []
    assert output.verdict == "attributed" and output.citation_rule_ids == ["R002"]
